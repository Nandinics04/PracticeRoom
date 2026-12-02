import json
import os
from typing import Any, Literal

from pydantic import BaseModel, Field

from technical_graph import (
    _call_llm_json,
    _detect_candidate_question,
    _detect_opt_out,
    _short_spoken,
    load_local_env,
    resolve_chat_models,
)

BEHAVIORAL_SECTIONS = [
    "Warm-up & Pitch",
    "Resume Deep-Dive",
    "Core Competency Scenarios",
    "Culture Fit & Reverse Q&A",
]

# Theme banks only — never recite these as fixed scripts. The LLM authors a fresh question per candidate.
SECTION_BANKS = {
    "Warm-up & Pitch": [
        "personal pitch / tell me about yourself",
        "professional background walkthrough",
        "what motivates them toward software engineering / this role",
        "key strengths (with a concrete example)",
    ],
    "Resume Deep-Dive": [
        "internship or recent role ownership",
        "primary responsibilities on a named project",
        "a challenging task during that work",
        "one project they are proud of",
        "technical decisions and why",
        "individual contribution (I, not only we)",
        "what they learned",
    ],
    "Core Competency Scenarios": [
        "ownership / taking responsibility",
        "problem-solving a complex issue",
        "disagreement with a teammate",
        "conflict or difficult team situation",
        "learning a new technology quickly",
        "tight deadline / time management",
        "a mistake and the learning",
        "improving a process (initiative)",
        "receiving constructive criticism",
        "decision with limited information",
    ],
    "Culture Fit & Reverse Q&A": [
        "why this company / role",
        "work environment where they perform best",
        "how they handle manager feedback",
        "where they see themselves in a few years",
        "why hire them (crisp differentiator)",
        "invite their reverse questions",
    ],
}

BEHAVIORAL_THEMES = [
    "Introduction & Background (journey, motivation, strengths/growth)",
    "Ownership & Responsibility (challenging task, initiative, deadlines, mistakes, priorities)",
    "Teamwork & Collaboration (disagreements, helping teammates, unequal contribution)",
    "Problem-Solving & Decision-Making (complex problems, incomplete info, pivots)",
    "Adaptability & Learning (new tech fast, shifting requirements, criticism)",
    "Leadership & Initiative (improving a process, influencing without authority)",
    "Motivation & Career Goals (why this role, trajectory, reverse questions)",
]
LEVEL_CALIBRATION = {
    "entry": "Entry / Junior (0-2 yrs): Focus on coachability, learning from mistakes, teamwork, and handling blockers.",
    "mid": "Mid-Level (2-5 yrs): Focus on end-to-end ownership, pushing back on requirements, and resolving peer disagreements.",
    "senior": "Senior+ (5+ yrs): Focus on cross-team influence, organizational ambiguity, mentoring, and strategic trade-offs.",
}


class ResumeAnchor(BaseModel):
    project_or_bullet: str = Field(min_length=4, max_length=160)
    angle_to_probe: str = Field(min_length=6, max_length=200)


class PlannedBehavioralQuestion(BaseModel):
    sectionName: str
    prompt: str = Field(min_length=12)
    followUpPrompt: str = Field(min_length=8)


class BehavioralBlueprint(BaseModel):
    reasoning: str = Field(default="", max_length=600)
    competencies: list[str] = Field(min_length=2, max_length=3)
    resume_anchors: list[ResumeAnchor] = Field(min_length=1, max_length=2)
    questions: list[PlannedBehavioralQuestion] = Field(min_length=4, max_length=4)


class StarStatus(BaseModel):
    situation: bool
    task: bool
    action: bool
    result: bool


class BehavioralTurnEvaluation(BaseModel):
    reasoning: str = Field(default="", max_length=500)
    star_status: StarStatus
    pronoun_flag: Literal["strong_i", "mostly_we", "vague_hypothetical"]
    red_flags: list[str] = Field(default_factory=list)
    next_action: Literal[
        "PROBE_ACTION",
        "PROBE_RESULT",
        "CHALLENGE_DECISION",
        "ANSWER_CANDIDATE_QUESTION",
        "MOVE_NEXT_COMPETENCY",
    ]
    probe_focus: str = Field(max_length=220)
    rubric_note: str = Field(min_length=5, max_length=220)
    topic_summary: str = Field(min_length=5, max_length=220)


class BehavioralConductorOutput(BaseModel):
    reasoning: str = Field(default="", max_length=500)
    spoken_line: str = Field(min_length=8, max_length=360)
    hint: str = Field(default="", max_length=200)
    internal_note: str = Field(default="", max_length=120)


def _blueprint_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "reasoning": {"type": "string"},
            "competencies": {"type": "array", "items": {"type": "string"}},
            "resume_anchors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "project_or_bullet": {"type": "string"},
                        "angle_to_probe": {"type": "string"},
                    },
                    "required": ["project_or_bullet", "angle_to_probe"],
                },
            },
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "sectionName": {"type": "string"},
                        "prompt": {"type": "string"},
                        "followUpPrompt": {"type": "string"},
                    },
                    "required": ["sectionName", "prompt", "followUpPrompt"],
                },
            },
        },
        "required": ["reasoning", "competencies", "resume_anchors", "questions"],
    }


def _shadow_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "reasoning": {"type": "string"},
            "star_status": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "situation": {"type": "boolean"},
                    "task": {"type": "boolean"},
                    "action": {"type": "boolean"},
                    "result": {"type": "boolean"},
                },
                "required": ["situation", "task", "action", "result"],
            },
            "pronoun_flag": {"type": "string", "enum": ["strong_i", "mostly_we", "vague_hypothetical"]},
            "red_flags": {"type": "array", "items": {"type": "string"}},
            "next_action": {
                "type": "string",
                "enum": [
                    "PROBE_ACTION",
                    "PROBE_RESULT",
                    "CHALLENGE_DECISION",
                    "ANSWER_CANDIDATE_QUESTION",
                    "MOVE_NEXT_COMPETENCY",
                ],
            },
            "probe_focus": {"type": "string"},
            "rubric_note": {"type": "string"},
            "topic_summary": {"type": "string"},
        },
        "required": [
            "reasoning",
            "star_status",
            "pronoun_flag",
            "red_flags",
            "next_action",
            "probe_focus",
            "rubric_note",
            "topic_summary",
        ],
    }


def _conductor_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "reasoning": {"type": "string"},
            "spoken_line": {"type": "string"},
            "hint": {"type": "string"},
            "internal_note": {"type": "string"},
        },
        "required": ["reasoning", "spoken_line", "hint", "internal_note"],
    }


def _section_bank_lines() -> str:
    blocks = []
    for section, themes in SECTION_BANKS.items():
        blocks.append(f"{section}:\n" + "\n".join(f"  - {theme}" for theme in themes))
    return "\n".join(blocks)


def plan_behavioral_interview(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Generate a dynamic 4-section behavioral interview blueprint from Resume + JD + Role + Level."""
    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    strong, fast = resolve_chat_models(base, configured)
    plan_models = [fast] if fast == strong else [fast, strong]

    level = str(payload.get("experienceLevel") or "mid").lower()
    calibration = LEVEL_CALIBRATION.get(level, LEVEL_CALIBRATION["mid"])
    sections = [str(s) for s in (payload.get("sections") or BEHAVIORAL_SECTIONS)]
    # Shorter theme cues keep prepare faster without losing structure.
    compact_banks = "\n".join(
        f"{section}: " + "; ".join(themes[:4])
        for section, themes in SECTION_BANKS.items()
    )

    system_prompt = f"""You are a Hiring Manager designing a behavioral interview.
Return JSON only: reasoning, competencies, resume_anchors, questions. Be concise.

Calibration:
{calibration}

Sections in order {sections}:
Warm-up & Pitch → Resume Deep-Dive → Core Competency Scenarios → Culture Fit & Reverse Q&A.

Theme cues (inspire only; rewrite for THIS resume/JD; never paste):
{compact_banks}

Rules:
- Exactly one question per sectionName. Copy names exactly.
- Each prompt: 1-2 short spoken sentences, under 35 words, ONE question.
- followUpPrompt = private STAR claim (I-action / result / tradeoff), never a second spoken ask.
- Do not invent employers/projects not in the inputs.
- Culture Fit should invite a reverse question."""

    brief = {
        "company": str(payload.get("company") or ""),
        "role": str(payload.get("role") or ""),
        "experienceLevel": level,
        "difficulty": str(payload.get("difficulty") or "medium"),
        "skills": (payload.get("skills") or [])[:8],
        "description": str(payload.get("description") or "")[:400],
        "resume": str(payload.get("resume") or "")[:1100],
        "materials": str(payload.get("materials") or "")[:500],
        "sections": sections,
    }

    blueprint = None
    for model in plan_models:
        parsed = _call_llm_json(
            model=model,
            system_prompt=system_prompt,
            user_payload=json.dumps(brief),
            schema_name="behavioral_blueprint",
            schema=_blueprint_schema(),
            max_tokens=650,
            temperature=0.35,
            timeout=9,
        )
        if not parsed:
            continue
        try:
            blueprint = BehavioralBlueprint.model_validate(parsed)
            break
        except Exception:
            continue
    if blueprint is None:
        return None

    questions = []
    for idx, section_name in enumerate(sections):
        q = blueprint.questions[idx] if idx < len(blueprint.questions) else blueprint.questions[-1]
        questions.append({
            "sectionName": section_name,
            "prompt": _short_spoken(q.prompt),
            "followUpPrompt": q.followUpPrompt.strip(),
        })
    return {
        "questions": questions,
        "competencies": blueprint.competencies,
        "resume_anchors": [a.model_dump() for a in blueprint.resume_anchors],
    }


def opening_behavioral_turn(payload: dict[str, Any]) -> dict[str, Any]:
    """Generate a dynamic LLM opening greeting for behavioral interviews (no static strings)."""
    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    _strong, model = resolve_chat_models(base, configured)

    role = str(payload.get("role") or "this role").strip()
    company = str(payload.get("company") or "").strip()
    level = str(payload.get("experienceLevel") or "mid")
    seed = str(payload.get("plannedPrompt") or "").strip()

    system_prompt = """You are a Hiring Manager starting the Warm-up & Pitch section of a behavioral interview.
Use brief Chain-of-Thought in "reasoning" first, then return JSON: reasoning, spoken_line, hint, internal_note.
spoken_line: crisp 1-2 sentence welcome for this role/company, then ONE warm-up ask (pitch, background, or motivation) rewritten for this candidate — not a fixed script.
Do NOT praise excessively. Under 35 words. hint is ""."""

    parsed = _call_llm_json(
        model=model,
        system_prompt=system_prompt,
        user_payload=json.dumps({
            "role": role,
            "company": company,
            "experienceLevel": level,
            "seed": seed,
            "warmupThemes": SECTION_BANKS["Warm-up & Pitch"],
        }),
        schema_name="behavioral_opening",
        schema=_conductor_schema(),
        max_tokens=160,
        temperature=0.45,
        timeout=6,
    )
    if parsed:
        try:
            out = BehavioralConductorOutput.model_validate(parsed)
            return {"prompt": _short_spoken(out.spoken_line), "hint": ""}
        except Exception:
            pass
    if seed:
        return {"prompt": _short_spoken(seed), "hint": ""}
    where = f" at {company}" if company else ""
    return {
        "prompt": f"Thanks for joining for the {role} conversation{where}. Give me a quick snapshot of your recent work and what drew you to this role.",
        "hint": "",
    }


def _evaluate_behavioral_turn(payload: dict[str, Any]) -> tuple[dict[str, Any], str, bool]:
    answer = str(payload.get("answer") or "").strip()
    section = str(payload.get("section") or "Warm-up & Pitch")
    probes = int(payload.get("probes") or 0)
    force_transition = bool(payload.get("forceTransition"))
    wrap_up_flag = bool(payload.get("wrapUpSection"))
    difficulty = str(payload.get("difficulty") or "medium").lower()

    if str(payload.get("phase") or "") == "clarify" or _detect_candidate_question(answer):
        return {
            "star_status": {"situation": False, "task": False, "action": False, "result": False},
            "pronoun_flag": "strong_i",
            "red_flags": [],
            "next_action": "ANSWER_CANDIDATE_QUESTION",
            "probe_focus": answer[:180],
            "rubric_note": f"Candidate asked a question or doubt in {section}.",
            "topic_summary": f"Answered candidate question in {section}.",
        }, "", True

    opt_out = _detect_opt_out(answer)
    if opt_out:
        leave_now = force_transition or wrap_up_flag
        return {
            "star_status": {"situation": False, "task": False, "action": False, "result": False},
            "pronoun_flag": "strong_i",
            "red_flags": ["honest_opt_out"],
            "next_action": "MOVE_NEXT_COMPETENCY" if leave_now else "CHALLENGE_DECISION",
            "probe_focus": "" if leave_now else f"Fresh related scenario still inside {section}",
            "rubric_note": (
                f"Honest pass in {section}; section time ended so transitioning."
                if leave_now
                else f"Honest pass in {section}; rotating to another question while time remains."
            ),
            "topic_summary": (
                f"Moved past {section} on candidate opt-out."
                if leave_now
                else f"Opted out of one thread in {section}; staying for another question."
            ),
        }, opt_out, False

    if force_transition:
        return {
            "star_status": {"situation": True, "task": True, "action": True, "result": True},
            "pronoun_flag": "strong_i",
            "red_flags": [],
            "next_action": "MOVE_NEXT_COMPETENCY",
            "probe_focus": "",
            "rubric_note": f"Completed {section} time limit.",
            "topic_summary": f"Completed {section}.",
        }, "", False

    if bool(payload.get("rotateTopicInSection")):
        return {
            "star_status": {"situation": True, "task": True, "action": True, "result": True},
            "pronoun_flag": "strong_i",
            "red_flags": [],
            "next_action": "CHALLENGE_DECISION",
            "probe_focus": f"Start a fresh scenario or new angle inside {section} (2 follow-ups reached on prior story).",
            "rubric_note": f"Completed story thread in {section}; rotating to new topic in same section.",
            "topic_summary": f"Rotated to a fresh {section} scenario.",
        }, "", False

    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    _strong, fast_model = resolve_chat_models(base, configured)

    system_prompt = f"""You are a silent Shadow Evaluator (STAR Completeness & Authenticity Detector) for a behavioral interview.
Think step-by-step in "reasoning" first (private), then return JSON with keys: reasoning, star_status, pronoun_flag, red_flags, next_action, probe_focus, rubric_note, topic_summary.

Current section theme bank (for judging whether they covered this section's intent — do not invent new spoken questions here):
{chr(10).join('- ' + t for t in SECTION_BANKS.get(section, SECTION_BANKS['Core Competency Scenarios']))}

In "reasoning":
1. Check if the candidate asked a question/doubt or expressed confusion.
2. Evaluate which STAR elements (situation, task, action, result) are genuinely present.
3. Check pronoun ownership ("strong_i" vs "mostly_we" vs "vague_hypothetical").
4. Choose the single highest-signal next_action:
   - PROBE_ACTION: situation given, or mostly_we/vague_hypothetical, and individual actions are unclear.
   - PROBE_RESULT: actions described, but outcome, metrics, or learnings are missing.
   - CHALLENGE_DECISION: STAR is solid and difficulty is medium/hard — stress-test pushback, trade-offs, or alternatives.
   - MOVE_NEXT_COMPETENCY: STAR is complete for this thread, or wrap_up_flag is true, or Culture Fit reverse-Q is done.
- probe_focus: exact detail or quote from their last reply to ask about next.
- rubric_note: 1-sentence evidence note for the final report."""

    eval_input = {
        "section": section,
        "asked": str(payload.get("asked") or "")[:360],
        "answer": answer[:800],
        "difficulty": difficulty,
        "experienceLevel": str(payload.get("experienceLevel") or "mid"),
        "probes": probes,
        "wrap_up_flag": wrap_up_flag,
        "compressedSummary": str(payload.get("compressedSummary") or "")[:400],
    }

    parsed = _call_llm_json(
        model=fast_model,
        system_prompt=system_prompt,
        user_payload=json.dumps(eval_input),
        schema_name="behavioral_shadow_eval",
        schema=_shadow_schema(),
        max_tokens=240,
        temperature=0.1,
        timeout=5,
    )
    if parsed:
        try:
            validated = BehavioralTurnEvaluation.model_validate(parsed)
            return validated.model_dump(), "", False
        except Exception:
            pass

    words = answer.split()
    has_i = any(w.lower() in {"i", "my", "me", "mine"} for w in words)
    has_we = any(w.lower() in {"we", "our", "us"} for w in words)
    return {
        "star_status": {
            "situation": len(words) >= 12,
            "task": len(words) >= 18,
            "action": has_i and len(words) >= 20,
            "result": len(words) >= 45,
        },
        "pronoun_flag": "strong_i" if has_i else ("mostly_we" if has_we else "vague_hypothetical"),
        "red_flags": [] if has_i else ["unclear_personal_ownership"],
        "next_action": "PROBE_RESULT" if (has_i and len(words) >= 25) else "PROBE_ACTION",
        "probe_focus": answer[:160],
        "rubric_note": f"Evaluated {section} response ({len(words)} words).",
        "topic_summary": f"Discussed {section}.",
    }, "", False


def run_behavioral_turn(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute one Behavioral Shadow Evaluator + Conductor turn."""
    evaluation, outcome, clarifying = _evaluate_behavioral_turn(payload)
    section = str(payload.get("section") or "Warm-up & Pitch")
    next_section = str(payload.get("nextSection") or "")
    role = str(payload.get("role") or "this role")
    level = str(payload.get("experienceLevel") or "mid")
    practice_mode = str(payload.get("practiceMode") or "real")
    wrap_up_flag = bool(payload.get("wrapUpSection"))
    force_transition = bool(payload.get("forceTransition"))
    remaining_time = max(0, int(payload.get("allocatedSeconds") or 0) - int(payload.get("elapsedSeconds") or 0))
    next_action = evaluation["next_action"]

    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    conductor_model, _fast = resolve_chat_models(base, configured)

    section_themes = SECTION_BANKS.get(section, SECTION_BANKS["Core Competency Scenarios"])
    clarifying = next_action == "ANSWER_CANDIDATE_QUESTION" or clarifying
    asked_line = str(payload.get("asked") or "").strip()
    candidate_line = str(payload.get("answer") or "").strip()

    if clarifying:
        system_prompt = f"""You are a Hiring Manager in a live behavioral interview for a {role} ({level}) role.
The candidate asked YOU a question or expressed confusion. Return JSON: reasoning, spoken_line, hint, internal_note.

spoken_line must:
1) Answer their doubt in plain language first (do not dodge; do not quiz them on the word).
2) Then re-ask the interview idea simply, tied to a concrete past example from their work.
3) End with at most ONE question.

Keep it natural and brief (2-3 sentences). hint is "" unless practiceMode is "coach"."""
        max_tokens = 240
        temperature = 0.4
        timeout = 10
        max_sentences = 3
    else:
        system_prompt = f"""You are a hiring manager in a live behavioral interview for a {role} ({level}) role — real conversation, not a script.
Current Section: {section} | Remaining Time: {remaining_time}s
Shadow directive: {next_action} -> Focus: {evaluation.get('probe_focus', '')}
Pronoun Flag: {evaluation.get('pronoun_flag', 'strong_i')} | Wrap-up: {wrap_up_flag}

Return JSON: reasoning, spoken_line, hint, internal_note.

Theme bank (inspire only — NEVER paste verbatim):
{chr(10).join('- ' + t for t in section_themes)}

Speak like a live interviewer:
1. Credit ONE concrete detail from their story (project, teammate, decision) — do not paste their whole answer.
2. Ask exactly ONE follow-up a real interviewer would ask next.
3. Vary phrasing. Short acknowledgments only. No cheesy praise. No multi-part questions.
4. spoken_line under ~40 words.

Directives:
- vague_hypothetical → pull to a concrete past event
- mostly_we / PROBE_ACTION → what THEY personally did
- PROBE_RESULT → outcome, metric, or learning
- CHALLENGE_DECISION → pushback, alternatives, tradeoffs
- MOVE_NEXT with wrap/force → bridge to {next_section or 'closing'}
- MOVE_NEXT with time left → fresh scenario still in {section}; do not name next section
- nextHint is private — rewrite; never recite
- hint is "" unless practiceMode is "coach"."""
        max_tokens = 200
        temperature = 0.55
        timeout = 10
        max_sentences = 2

    conductor_input = {
        "section": section,
        "nextSection": next_section,
        "asked": asked_line[:400],
        "candidateSaid": candidate_line[:700],
        "compressedSummary": str(payload.get("compressedSummary") or "")[:400],
        "nextHint": str(payload.get("nextSeed") or payload.get("plannedPrompt") or "")[:360],
        "practiceMode": practice_mode,
        "forceTransition": force_transition,
        "outcome": outcome,
        "sectionThemes": section_themes,
        "nextAction": next_action,
        "probeFocus": evaluation.get("probe_focus", ""),
        "duty": "Answer their question first, then continue." if clarifying else "Probe interactively from their story.",
    }

    parsed = _call_llm_json(
        model=conductor_model,
        system_prompt=system_prompt,
        user_payload=json.dumps(conductor_input),
        schema_name="behavioral_conductor",
        schema=_conductor_schema(),
        max_tokens=max_tokens,
        temperature=temperature,
        timeout=timeout,
    )

    spoken = ""
    hint = ""
    if parsed:
        try:
            out = BehavioralConductorOutput.model_validate(parsed)
            spoken = _short_spoken(out.spoken_line, max_sentences=max_sentences)
            hint = out.hint.strip() if practice_mode == "coach" else ""
        except Exception:
            spoken = ""

    honest_pass = outcome in {"polite_opt_out", "conceptual_pass"}
    leave_section = force_transition or (wrap_up_flag and (next_action == "MOVE_NEXT_COMPETENCY" or honest_pass))
    if not spoken:
        if leave_section:
            if next_section:
                seed = str(payload.get("nextSeed") or "").strip()
                bridge = "No problem at all." if outcome == "polite_opt_out" else ("That makes sense." if outcome == "conceptual_pass" else "Got it,")
                spoken = _short_spoken(
                    f"{bridge} Let's move to {next_section}. {seed}" if seed else f"{bridge} Let's move to {next_section}. Tell me about a specific situation from your recent work."
                )
            else:
                spoken = "Thank you for sharing those examples today. That wraps up our behavioral interview."
        elif honest_pass:
            bridge = "No problem at all." if outcome == "polite_opt_out" else "That makes sense."
            spoken = f"{bridge} Different question in this section — tell me about another concrete situation that shows the same skill."
        elif clarifying:
            base_ask = asked_line or "a concrete example from your own past work"
            spoken = _short_spoken(
                f"Good question — I want a real past situation, not a hypothetical. "
                f"Putting it simply: {base_ask[:140].rstrip('.?')}? "
                f"What did you personally do, and what changed afterward?",
                max_sentences=3,
            )
        elif next_action == "MOVE_NEXT_COMPETENCY":
            spoken = "Got it. Staying in this section — tell me about a different situation that shows the same skill."
        elif evaluation.get("pronoun_flag") == "vague_hypothetical":
            spoken = "Tell me about a concrete time when that actually happened, rather than how you would usually handle it."
        elif next_action == "PROBE_RESULT":
            spoken = "What happened after you took that action, and what measurable result followed?"
        elif next_action == "CHALLENGE_DECISION":
            spoken = "If someone pushed back on that choice, how did you defend it, and what would you change now?"
        else:
            focus = evaluation.get("probe_focus") or "that decision"
            spoken = f"Got it — you mentioned {str(focus)[:80]}. What was your specific role, and what part did you personally execute?"

    # Leave only on hard clock or soft wrap. Honest pass with time left stays in-section.
    if leave_section:
        api_action = "advance" if next_section else "finish"
    else:
        api_action = "stay"

    return {
        "sectionName": section,
        "prompt": spoken,
        "action": api_action,
        "hint": hint,
        "clarifying": clarifying,
        "outcome": outcome or None,
        "rubricNote": evaluation.get("rubric_note", ""),
        "topicSummary": evaluation.get("topic_summary", ""),
        "starStatus": evaluation.get("star_status"),
        "pronounFlag": evaluation.get("pronoun_flag"),
    }
