import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

DIFFICULTY_MATRIX = {
    ("entry", "easy"): "Junior / Easy: Focus on syntax, core data structures, basic API design, and clear walkthroughs of resume projects.",
    ("entry", "medium"): "Junior / Medium: Focus on core mechanisms, data flow in resume projects, and basic edge cases.",
    ("entry", "hard"): "Junior / Hard: Focus on core mechanisms, concrete input/output tracing, and one breaking edge case.",
    ("mid", "easy"): "Mid / Easy: Focus on clear system walkthroughs, practical API choices, and basic tradeoffs.",
    ("mid", "medium"): "Mid / Medium: Focus on trade-offs, edge cases, failure handling, and debugging bottlenecks.",
    ("mid", "hard"): "Mid / Hard: Focus on trade-offs under load, concurrency/caching edge cases, and failure recovery.",
    ("senior", "easy"): "Senior / Easy: Focus on architectural ownership, practical tradeoffs, and verification.",
    ("senior", "medium"): "Senior / Medium: Focus on ambiguity, scale constraints, failure modes, and operational tradeoffs.",
    ("senior", "hard"): "Senior / Hard: Focus on ambiguity, scale constraints, cross-team alignment, and cascading system failure modes.",
}

FORBIDDEN_TECHNICAL_PHRASES = (
    "tell me about a time",
    "disagreed with",
    "team look like",
    "looking back",
    "project you owned",
    "what would you do differently",
    "personally own in that situation",
)


class TechnicalHook(BaseModel):
    section: Literal["Background", "Core concepts", "Follow-ups"]
    topic: str = Field(min_length=3, max_length=120)
    source: Literal["resume", "jd", "skills"]
    claim_to_probe: str = Field(min_length=5, max_length=200)


class PlannedSectionQuestion(BaseModel):
    sectionName: str
    prompt: str = Field(min_length=15)
    followUpPrompt: str = Field(min_length=10)


class TechnicalBlueprint(BaseModel):
    hooks: list[TechnicalHook] = Field(min_length=2, max_length=4)
    questions: list[PlannedSectionQuestion] = Field(min_length=3, max_length=3)


class ShadowEvaluation(BaseModel):
    score: int = Field(ge=1, le=5)
    signal_detected: str = Field(min_length=3, max_length=80)
    next_action: Literal[
        "PROBE_DEEPER",
        "PIVOT_HARDER",
        "GIVE_HINT",
        "MOVE_NEXT_TOPIC",
        "ANSWER_CANDIDATE_QUESTION",
    ]
    target_claim: str = Field(max_length=220)
    rubric_note: str = Field(min_length=5, max_length=220)
    topic_summary: str = Field(min_length=5, max_length=220)


class ConductorOutput(BaseModel):
    spoken_line: str = Field(min_length=10, max_length=360)
    hint: str = Field(default="", max_length=200)
    internal_note: str = Field(default="", max_length=120)


class TechnicalTurnState(TypedDict, total=False):
    payload: dict[str, Any]
    evaluation: dict[str, Any]
    conductor: dict[str, Any]
    outcome: str
    clarifying: bool


def load_local_env() -> None:
    path = Path(__file__).with_name(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"'))


def difficulty_guidance(level: str, difficulty: str) -> str:
    return DIFFICULTY_MATRIX.get(
        (level.lower(), difficulty.lower()),
        DIFFICULTY_MATRIX[("mid", "medium")],
    )


def has_behavioral_drift(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in FORBIDDEN_TECHNICAL_PHRASES)


def _short_spoken(value: str, max_sentences: int = 2) -> str:
    text = " ".join(value.split()).strip()
    parts = re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", text)
    return " ".join(part.strip() for part in parts[:max_sentences]).strip()


def _reply_text(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    for part in (content, message.get("reasoning"), message.get("reasoning_content")):
        if part and str(part).strip():
            return str(part).strip()
    return ""


def resolve_chat_models(base: str, configured: str) -> tuple[str, str]:
    """Return (strong/live, fast) model ids. Prefer the configured Groq catalog (often openai/gpt-oss-*)."""
    configured = (configured or "").strip() or "gpt-4o-mini"
    if "groq.com" not in base:
        return configured, configured
    if "gpt-oss" in configured:
        strong = configured
        fast = "openai/gpt-oss-20b" if "120b" in configured else configured
        return strong, fast
    # Keep classic llama ids only when the user explicitly configured them.
    if configured.startswith("llama") or "llama" in configured:
        return configured, "llama-3.1-8b-instant"
    return configured, configured


def _fallback_models(base: str, current: str) -> list[str]:
    strong, fast = resolve_chat_models(base, os.environ.get("PRACTICE_ROOM_LLM_MODEL", current))
    ordered = [current, strong, fast, "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    seen: set[str] = set()
    out: list[str] = []
    for item in ordered:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _call_llm_json(
    model: str,
    system_prompt: str,
    user_payload: str,
    schema_name: str,
    schema: dict[str, Any],
    max_tokens: int,
    temperature: float,
    timeout: int,
) -> dict[str, Any] | None:
    load_local_env()
    key = os.environ.get("PRACTICE_ROOM_LLM_KEY", "").strip()
    if not key:
        return None
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    body: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ],
    }
    use_json_object = "groq.com" in base
    candidates = _fallback_models(base, model)
    for index, candidate in enumerate(candidates):
        body["model"] = candidate
        attempt_body = dict(body)
        # gpt-oss on Groq needs reasoning_effort; json_object alone often 400s.
        if "gpt-oss" in candidate:
            attempt_body["reasoning_effort"] = "low"
            attempt_body["max_tokens"] = max(int(max_tokens), 320)
        if use_json_object:
            attempt_body["response_format"] = {"type": "json_object"}
        request = urllib.request.Request(
            f"{base}/chat/completions",
            data=json.dumps(attempt_body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": BROWSER,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            text = _reply_text(data["choices"][0]["message"])
            if text.startswith("```"):
                text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
            found = re.search(r"\{.*\}", text, re.S)
            parsed = json.loads(found.group(0) if found else text)
            if isinstance(parsed, dict):
                return parsed
            return None
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:400]
            if error.code == 400 and use_json_object and ("response_format" in detail or "json" in detail.lower()):
                use_json_object = False
                continue
            if error.code in (400, 404) and index + 1 < len(candidates):
                continue
            return None
        except (TimeoutError, urllib.error.URLError, json.JSONDecodeError, KeyError, IndexError, TypeError):
            if index + 1 < len(candidates):
                continue
            return None
    return None


def _planner_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "hooks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "section": {"type": "string", "enum": ["Background", "Core concepts", "Follow-ups"]},
                        "topic": {"type": "string"},
                        "source": {"type": "string", "enum": ["resume", "jd", "skills"]},
                        "claim_to_probe": {"type": "string"},
                    },
                    "required": ["section", "topic", "source", "claim_to_probe"],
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
        "required": ["hooks", "questions"],
    }


def _shadow_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "score": {"type": "integer"},
            "signal_detected": {"type": "string"},
            "next_action": {
                "type": "string",
                "enum": [
                    "PROBE_DEEPER",
                    "PIVOT_HARDER",
                    "GIVE_HINT",
                    "MOVE_NEXT_TOPIC",
                    "ANSWER_CANDIDATE_QUESTION",
                ],
            },
            "target_claim": {"type": "string"},
            "rubric_note": {"type": "string"},
            "topic_summary": {"type": "string"},
        },
        "required": ["score", "signal_detected", "next_action", "target_claim", "rubric_note", "topic_summary"],
    }


def _conductor_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "spoken_line": {"type": "string"},
            "hint": {"type": "string"},
            "internal_note": {"type": "string"},
        },
        "required": ["spoken_line", "hint", "internal_note"],
    }


def plan_skill_interview(payload: dict[str, Any]) -> dict[str, Any] | None:
    """One content section after intro: Skill concepts for the named skills."""
    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    strong, fast = resolve_chat_models(base, configured)
    plan_models = [fast] if fast == strong else [fast, strong]

    level = str(payload.get("experienceLevel") or "mid")
    difficulty = str(payload.get("difficulty") or "medium")
    calibration = difficulty_guidance(level, difficulty)
    skills = [str(skill).strip() for skill in (payload.get("skills") or []) if str(skill).strip()]
    topic = ", ".join(skills[:6]) or str(payload.get("topic") or "the skill")
    sections = [str(s) for s in (payload.get("sections") or ["Skill concepts"])]
    section_name = sections[0] if sections else "Skill concepts"

    system_prompt = f"""You are a skill-depth interviewer.
Build one concept question for a skill practice round (introduction is handled separately).
Return JSON only matching the schema.

Calibration:
{calibration}

Rules:
1. Focus only on these skills: {topic}.
2. Write exactly 1 question for sectionName "{section_name}".
3. Ask for a concept walk-through with one concrete input, the result, and a cost or tradeoff.
4. Use the resume only to personalize examples; do not invent tools not present.
5. NEVER use behavioral STAR prompts.
6. followUpPrompt is a private claim (never read aloud).
7. Prompt: ONE spoken question, 1-2 short sentences."""

    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "hooks": {
                "type": "array",
                "minItems": 1,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "section": {"type": "string"},
                        "topic": {"type": "string"},
                        "source": {"type": "string", "enum": ["resume", "jd", "skills"]},
                        "claim_to_probe": {"type": "string"},
                    },
                    "required": ["section", "topic", "source", "claim_to_probe"],
                },
            },
            "questions": {
                "type": "array",
                "minItems": 1,
                "maxItems": 1,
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
        "required": ["hooks", "questions"],
    }

    brief = {
        "skills": skills[:8],
        "experienceLevel": level,
        "difficulty": difficulty,
        "persona": str(payload.get("persona") or "recruiter"),
        "resume": str(payload.get("resume") or "")[:1100],
        "materials": str(payload.get("materials") or "")[:500],
        "sections": [section_name],
    }

    for model in plan_models:
        parsed = _call_llm_json(
            model=model,
            system_prompt=system_prompt,
            user_payload=json.dumps(brief),
            schema_name="skill_blueprint",
            schema=schema,
            max_tokens=350,
            temperature=0.3,
            timeout=9,
        )
        if not parsed:
            continue
        questions = parsed.get("questions") or []
        if not questions:
            continue
        prompt = str(questions[0].get("prompt") or "").strip()
        follow = str(questions[0].get("followUpPrompt") or "").strip()
        if not prompt or has_behavioral_drift(prompt):
            continue
        return {
            "questions": [{
                "sectionName": section_name,
                "prompt": _short_spoken(prompt),
                "followUpPrompt": follow or f"Claim to test: they can apply {topic} on a concrete input with a cost.",
            }],
            "hooks": parsed.get("hooks") or [],
        }
    return None


def plan_technical_interview(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Parse Resume + JD + Role + Level into a structured Technical Blueprint (hooks + 3 section questions)."""
    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    strong, fast = resolve_chat_models(base, configured)
    # Prefer the fast sibling for prepare latency; fall back to strong once if needed.
    plan_models = [fast] if fast == strong else [fast, strong]

    level = str(payload.get("experienceLevel") or "mid")
    difficulty = str(payload.get("difficulty") or "medium")
    calibration = difficulty_guidance(level, difficulty)
    sections = [str(s) for s in (payload.get("sections") or ["Background", "Core concepts", "Follow-ups"])]

    system_prompt = f"""You are a senior technical interview architect.
Build a structured Technical Interview Blueprint from the candidate's form inputs.
Return JSON only matching the schema. Be concise.

Calibration:
{calibration}

Rules:
1. Extract 2 to 3 concrete technical hooks from resume/JD/skills (never invent tools not present).
2. Write exactly 3 questions for sectionNames in order: {sections}.
   - Background: one resume system — architecture/data flow/design choice.
   - Core concepts: one stack fundamental with a concrete input/cost.
   - Follow-ups: one JD/role requirement under missing detail or failure.
3. Each prompt: ONE spoken question, 1-2 short sentences.
4. NEVER use behavioral STAR prompts.
5. followUpPrompt is a private claim (never read aloud)."""

    brief = {
        "company": str(payload.get("company") or ""),
        "role": str(payload.get("role") or ""),
        "experienceLevel": level,
        "difficulty": difficulty,
        "persona": str(payload.get("persona") or "recruiter"),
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
            schema_name="technical_blueprint",
            schema=_planner_schema(),
            max_tokens=550,
            temperature=0.3,
            timeout=9,
        )
        if not parsed:
            continue
        try:
            blueprint = TechnicalBlueprint.model_validate(parsed)
            break
        except Exception:
            continue
    if blueprint is None:
        return None

    questions = []
    for idx, section_name in enumerate(sections):
        q = blueprint.questions[idx] if idx < len(blueprint.questions) else blueprint.questions[-1]
        if has_behavioral_drift(q.prompt):
            return None
        questions.append({
            "sectionName": section_name,
            "prompt": _short_spoken(q.prompt),
            "followUpPrompt": q.followUpPrompt.strip(),
        })

    return {
        "questions": questions,
        "hooks": [hook.model_dump() for hook in blueprint.hooks],
    }


def _detect_opt_out(answer: str) -> str:
    text = re.sub(r"[^a-z' ]", " ", answer.lower())
    text = re.sub(r"\s+", " ", text).strip()
    if "what" in text and "mean" in text:
        return ""
    cues = (
        "don't know", "dont know", "do not know",
        "don't recall", "dont recall", "do not recall",
        "don't remember", "do not remember", "dont remember",
        "exact syntax", "no idea", "not sure", "not familiar",
        "haven't done", "have not done", "havent done",
        "haven't used", "have not used", "havent used",
        "haven't worked", "have not worked", "havent worked",
        "never done", "never used",
        "i'll work on it", "i will work on it", "ill work on it", "i can work on it",
        "brush up", "i'll look into", "i will look into", "look into it",
        "skip this", "next question", "pass on this", "move on",
    )
    if not any(cue in text for cue in cues):
        return ""
    explained = any(marker in text for marker in ("but ", "conceptually", "the idea", "it works", "works by", "in principle", "roughly "))
    if explained and len(text.split()) >= 12:
        return "conceptual_pass"
    return "polite_opt_out"


def _detect_candidate_question(answer: str) -> bool:
    raw = answer.strip()
    if not raw:
        return False
    text = re.sub(r"[^a-z'\s?]", " ", raw.lower())
    text = re.sub(r"\s+", " ", text).strip()
    cues = (
        "what does", "what do you mean", "what that means", "what this means", "what it means",
        "what is it mean", "what is the meaning", "mean of", "meaning of",
        "can you explain", "could you explain", "please explain", "explain me", "explain the question",
        "elaborate", "rephrase", "say that again", "say it again", "say again",
        "dont understand", "do not understand", "didnt understand", "did not understand",
        "didn't understand", "don't understand", "not understand",
        "i dont get", "i don't get", "i do not get", "i am confused", "im confused", "i'm confused",
        "i have a doubt", "my doubt", "my question is", "one question", "quick question",
        "what are you asking", "which question", "what question", "what was the question",
        "ask again", "can you repeat", "repeat the question", "clarify", "give an example",
        "can you give", "could you give", "how do you mean", "sorry what",
    )
    if any(cue in text for cue in cues):
        return True
    if "?" not in raw:
        return False
    words = text.replace("?", " ").split()
    if not words or len(words) > 45:
        return False
    starters = {
        "what", "why", "how", "which", "where", "when", "who", "can", "could",
        "would", "should", "is", "are", "do", "does", "did", "am", "may",
    }
    if words[0] in starters:
        return True
    return any(token in {"mean", "means", "meaning", "explain", "clarify", "doubt", "question", "example"} for token in words)


def _shadow_evaluator_node(state: TechnicalTurnState) -> TechnicalTurnState:
    payload = state["payload"]
    answer = str(payload.get("answer") or "").strip()
    section = str(payload.get("section") or "Background")
    probes = int(payload.get("probes") or 0)
    force_transition = bool(payload.get("forceTransition"))
    wrap_up_section = bool(payload.get("wrapUpSection"))
    phase = str(payload.get("phase") or "reply")

    if phase == "clarify" or _detect_candidate_question(answer):
        return {
            "clarifying": True,
            "outcome": "",
            "evaluation": {
                "score": 3,
                "signal_detected": "candidate_question",
                "next_action": "ANSWER_CANDIDATE_QUESTION",
                "target_claim": answer[:180],
                "rubric_note": f"Candidate asked for clarification in {section}.",
                "topic_summary": f"Clarifying question in {section}.",
            },
        }

    opt_out = _detect_opt_out(answer)
    if opt_out:
        # Time left → rotate to another question in THIS section. Time up → leave section.
        leave_now = force_transition or wrap_up_section
        return {
            "clarifying": False,
            "outcome": opt_out,
            "evaluation": {
                "score": 3 if opt_out == "conceptual_pass" else 2,
                "signal_detected": opt_out,
                "next_action": "MOVE_NEXT_TOPIC",
                "target_claim": "" if leave_now else f"Fresh technical angle still inside {section}",
                "rubric_note": (
                    f"Honest pass in {section}; section time ended so transitioning."
                    if leave_now
                    else f"Honest pass in {section}; rotating to another question while time remains."
                ),
                "topic_summary": (
                    f"Opted out in {section}; leaving section."
                    if leave_now
                    else f"Opted out of one thread in {section}; staying for another question."
                ),
            },
        }

    if force_transition:
        return {
            "clarifying": False,
            "outcome": "",
            "evaluation": {
                "score": 3,
                "signal_detected": "section_time_elapsed",
                "next_action": "MOVE_NEXT_TOPIC",
                "target_claim": answer[:160],
                "rubric_note": f"Section {section} time budget reached; transitioning.",
                "topic_summary": f"Completed {section} discussion.",
            },
        }

    if bool(payload.get("rotateTopicInSection")):
        return {
            "clarifying": False,
            "outcome": "",
            "evaluation": {
                "score": 4,
                "signal_detected": "rotate_topic_in_section",
                "next_action": "PIVOT_HARDER",
                "target_claim": f"Ask a fresh question on a different mechanism or edge case within {section}.",
                "rubric_note": f"Completed prior thread in {section}; rotating to a fresh question in same section.",
                "topic_summary": f"Rotated to a fresh {section} question.",
            },
        }

    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    _strong, fast_model = resolve_chat_models(base, configured)

    system_prompt = """You are a silent Shadow Evaluator for a live technical interview.
Evaluate the candidate's latest answer and return JSON only.

Decision rules for next_action:
- PROBE_DEEPER: The answer is vague, names a tool/buzzword without explaining how it works, or skips an edge case/failure mode. Set target_claim to the exact claim or tool from their answer to probe ("3-Why Rule").
- PIVOT_HARDER: The answer is solid and clear; raise the bar with a harder constraint, failure mode, or scale tradeoff.
- GIVE_HINT: The candidate is stuck or partially wrong; give a small nudge without giving away the answer.
- MOVE_NEXT_TOPIC: The candidate thoroughly answered the current question (or probes >= 2 and they covered enough), or wrapUpSection is true and we are ready to move on.

Never invent facts not in the answer. Keep rubric_note and topic_summary to one concise sentence each."""

    eval_input = {
        "section": section,
        "asked": str(payload.get("asked") or "")[:400],
        "answer": answer[:800],
        "probeNote": str(payload.get("probeNote") or "")[:200],
        "experienceLevel": str(payload.get("experienceLevel") or "mid"),
        "difficulty": str(payload.get("difficulty") or "medium"),
        "probes": probes,
        "wrapUpSection": wrap_up_section,
        "elapsedSeconds": payload.get("elapsedSeconds", 0),
        "allocatedSeconds": payload.get("allocatedSeconds", 0),
        "compressedSummary": str(payload.get("compressedSummary") or "")[:400],
    }

    parsed = _call_llm_json(
        model=fast_model,
        system_prompt=system_prompt,
        user_payload=json.dumps(eval_input),
        schema_name="shadow_evaluation",
        schema=_shadow_schema(),
        max_tokens=220,
        temperature=0.1,
        timeout=5,
    )
    if parsed:
        try:
            # Coerce flaky gpt-oss fields before strict validation.
            raw_score = parsed.get("score", 3)
            try:
                score = int(raw_score)
            except (TypeError, ValueError):
                score = 3
            parsed["score"] = min(5, max(1, score))
            signal = parsed.get("signal_detected")
            if not isinstance(signal, str) or len(signal.strip()) < 3:
                parsed["signal_detected"] = "answer_review"
            if not isinstance(parsed.get("target_claim"), str):
                parsed["target_claim"] = str(parsed.get("target_claim") or "")[:220]
            for key in ("rubric_note", "topic_summary"):
                value = parsed.get(key)
                if not isinstance(value, str) or len(value.strip()) < 5:
                    parsed[key] = f"Reviewed {section} response."
            action = str(parsed.get("next_action") or "PROBE_DEEPER")
            allowed = {"PROBE_DEEPER", "PIVOT_HARDER", "GIVE_HINT", "MOVE_NEXT_TOPIC", "ANSWER_CANDIDATE_QUESTION"}
            parsed["next_action"] = action if action in allowed else "PROBE_DEEPER"
            validated = ShadowEvaluation.model_validate(parsed)
            eval_dict = validated.model_dump()
            # Only force a topic change after several probes AND a strong score — never after one long answer.
            if probes >= 3 and eval_dict.get("score", 0) >= 4 and eval_dict["next_action"] in ("PROBE_DEEPER", "GIVE_HINT"):
                eval_dict["next_action"] = "PIVOT_HARDER"
            return {"clarifying": False, "outcome": "", "evaluation": eval_dict}
        except Exception:
            pass

    # Deterministic fallback if fast model failed/timed out — stay interactive inside the section.
    word_count = len(answer.split())
    if probes >= 3 and word_count >= 40:
        next_action = "PIVOT_HARDER"
    elif word_count >= 25:
        next_action = "PROBE_DEEPER"
    else:
        next_action = "GIVE_HINT" if word_count < 12 else "PROBE_DEEPER"
    return {
        "clarifying": False,
        "outcome": "",
        "evaluation": {
            "score": 4 if word_count >= 30 else 2,
            "signal_detected": "fallback_length_check",
            "next_action": next_action,
            "target_claim": answer[:140],
            "rubric_note": f"Evaluated {section} response ({word_count} words).",
            "topic_summary": f"Discussed {section}.",
        },
    }


def _conductor_node(state: TechnicalTurnState) -> TechnicalTurnState:
    payload = state["payload"]
    evaluation = state["evaluation"]
    next_action = evaluation["next_action"]
    section = str(payload.get("section") or "Background")
    next_section = str(payload.get("nextSection") or "")
    wrap_up_section = bool(payload.get("wrapUpSection"))
    force_transition = bool(payload.get("forceTransition"))
    practice_mode = str(payload.get("practiceMode") or "real")
    persona = str(payload.get("persona") or "recruiter")
    level = str(payload.get("experienceLevel") or "mid")
    difficulty = str(payload.get("difficulty") or "medium")
    calibration = difficulty_guidance(level, difficulty)

    persona_style = {
        "coach": "Warm, supportive, crisp. Never cheesy praise.",
        "recruiter": "Neutral, professional, concise.",
        "bar_raiser": "Direct, analytical, probes ownership, numbers, and tradeoffs.",
    }.get(persona, "Neutral, professional, concise.")

    outcome = str(state.get("outcome") or "")
    opted_out = outcome in {"polite_opt_out", "conceptual_pass"}
    leave_after_pass = opted_out and (force_transition or wrap_up_section)
    transition_directive = ""
    if opted_out and not leave_after_pass:
        transition_directive = (
            f"HONEST PASS WITH TIME LEFT: Say a brief 'no problem', then ask a DIFFERENT technical question "
            f"still inside {section} (new mechanism, failure mode, cost, or edge case). "
            "Do NOT name the next section. Do NOT re-ask the skipped question."
        )
    elif leave_after_pass and next_section:
        transition_directive = (
            f"HONEST PASS + SECTION TIME UP: Acknowledge briefly, then transition into {next_section} "
            "using nextHint (rewrite; do not recite)."
        )
    elif leave_after_pass and not next_section:
        transition_directive = "HONEST PASS / INTERVIEW COMPLETE: Thank the candidate concisely and close."
    elif force_transition and next_section:
        transition_directive = f"HARD SECTION TRANSITION: Smoothly wrap up {section} and transition into {next_section} using nextHint."
    elif force_transition and not next_section:
        transition_directive = "INTERVIEW COMPLETE: Thank the candidate concisely and close the interview."
    elif wrap_up_section and next_action == "MOVE_NEXT_TOPIC" and next_section:
        transition_directive = f"SOFT SECTION TRANSITION: Time is nearly up on {section}. Bridge briefly into {next_section} using nextHint (rewrite, do not recite)."
    elif wrap_up_section and next_action == "MOVE_NEXT_TOPIC" and not next_section:
        transition_directive = "INTERVIEW COMPLETE: Thank the candidate concisely and close the interview."
    elif wrap_up_section:
        transition_directive = f"SOFT WRAP-UP (80% time): Ask ONE closing/summary question for {section} instead of opening a deep new topic."
    elif next_action == "MOVE_NEXT_TOPIC":
        # Section clock still has time — stay interactive; rotate angle inside this section.
        transition_directive = (
            f"SAME SECTION, NEW ANGLE: Stay in {section}. Credit one detail from their answer, "
            "then ask a different harder technical question still in this section. Do not name the next section."
        )

    load_local_env()
    base = os.environ.get("PRACTICE_ROOM_LLM_BASE", "https://api.openai.com/v1").rstrip("/")
    configured = os.environ.get("PRACTICE_ROOM_LLM_MODEL", "gpt-4o-mini")
    conductor_model, _fast = resolve_chat_models(base, configured)

    clarifying = next_action == "ANSWER_CANDIDATE_QUESTION"
    asked_line = str(payload.get("asked") or "").strip()
    candidate_line = str(payload.get("answer") or "").strip()

    if clarifying:
        system_prompt = f"""You are a real technical interviewer in a live video interview (not a chatbot, not a quiz bot). Return JSON only.
Persona: {persona_style}

The candidate did not understand your last question. Speak naturally:
1) Briefly explain what you meant in plain language (define the hard word if needed). Do NOT quiz them on that word.
2) Restate the SAME interview idea more simply (use "asked"), still technical — data flow, mechanism, cost, or failure.
3) Ask exactly ONE clear question.
Sound human. No scripts, no "Got it — you mentioned …" parroting.
hint is "" unless practiceMode is "coach"."""
        max_tokens = 280
        temperature = 0.45
        timeout = 12
        max_sentences = 3
    else:
        system_prompt = f"""You are a real technical interviewer running a live interview for a {str(payload.get("role") or "Software Engineer")} role{(" at " + str(payload.get("company"))) if payload.get("company") else ""}.
This is a conversation, not a questionnaire or a chatbot. Return JSON only.
Persona: {persona_style}
Calibration: {calibration}

How a strong live interviewer sounds:
- Warm but sharp. Short acknowledgments ("Okay.", "Makes sense.", "Interesting."). Never cheesy praise.
- Pick ONE specific technical detail from their last answer (a system, tool, step, or claim) — name it once, do NOT paste their whole sentence back.
- Then ask exactly ONE follow-up that a real interviewer would ask next (how it works, what breaks, why that choice, cost, scale).
- Vary your wording every turn. Never reuse the same template twice.
- TTS will read spoken_line aloud: 1–2 natural sentences, about 10–22 words each.

Shadow directive (follow it):
- PROBE_DEEPER: dig into targetClaim / the mechanism they named.
- PIVOT_HARDER: raise the bar — failure mode, load, incomplete requirement, or tradeoff.
- GIVE_HINT: one small nudge, then a simpler ask.
- MOVE_NEXT_TOPIC: follow transitionDirective (may stay in section or bridge to next).
- ANSWER_CANDIDATE_QUESTION: explain first, then continue.

Hard rules:
- ONE question only. No multi-part stacks.
- Stay technical. Forbidden: "tell me about a time", "project you owned", "looking back", STAR stories.
- Never recite nextHint/planned seeds word-for-word — rewrite into a fresh spoken ask.
- hint is "" unless practiceMode is "coach"."""
        max_tokens = 220
        temperature = 0.55
        timeout = 10
        max_sentences = 2

    conductor_input = {
        "section": section,
        "nextSection": next_section,
        "asked": asked_line[:400],
        "candidateSaid": candidate_line[:700],
        "compressedSummary": str(payload.get("compressedSummary") or "")[:400],
        "nextAction": next_action,
        "signalDetected": evaluation.get("signal_detected", ""),
        "targetClaim": evaluation.get("target_claim", ""),
        "transitionDirective": "" if clarifying else transition_directive,
        "nextHint": str(payload.get("nextSeed") or payload.get("plannedPrompt") or "")[:360],
        "practiceMode": practice_mode,
        "company": str(payload.get("company") or ""),
        "role": str(payload.get("role") or ""),
        "skills": payload.get("skills") or [],
        "style": "live_real_interview",
        "duty": "Answer their question first, then continue the interview." if clarifying else "Sound like a real interviewer reacting live to their answer.",
    }

    parsed = _call_llm_json(
        model=conductor_model,
        system_prompt=system_prompt,
        user_payload=json.dumps(conductor_input),
        schema_name="conductor_output",
        schema=_conductor_schema(),
        max_tokens=max_tokens,
        temperature=temperature,
        timeout=timeout,
    )

    spoken = ""
    hint = ""
    if parsed:
        try:
            out = ConductorOutput.model_validate(parsed)
            spoken = _short_spoken(out.spoken_line, max_sentences=max_sentences)
            hint = out.hint.strip() if practice_mode == "coach" else ""
        except Exception:
            spoken = ""

    if not spoken or has_behavioral_drift(spoken):
        leave_section = (
            force_transition
            or (outcome in {"polite_opt_out", "conceptual_pass"} and (force_transition or wrap_up_section))
            or (wrap_up_section and next_action == "MOVE_NEXT_TOPIC" and outcome not in {"polite_opt_out", "conceptual_pass"})
        )
        if leave_section:
            if next_section:
                seed = str(payload.get("nextSeed") or "").strip()
                bridge = "No problem at all." if outcome == "polite_opt_out" else ("That makes sense." if outcome == "conceptual_pass" else "Got it.")
                if seed and not has_behavioral_drift(seed):
                    spoken = _short_spoken(f"{bridge} Let's move to {next_section}. {seed}")
                else:
                    spoken = f"{bridge} Let's move to {next_section}. Take one core concept for this role — on one concrete input, what happens, and what does it cost?"
            else:
                spoken = "Thank you for walking through those details with me. That completes the interview."
        elif outcome in {"polite_opt_out", "conceptual_pass"}:
            bridge = "No problem at all." if outcome == "polite_opt_out" else "That makes sense."
            if section.lower().startswith("core"):
                spoken = f"{bridge} Different question here — take one concept from your stack. On one concrete input, what happens, and what does it cost?"
            elif "follow" in section.lower():
                spoken = f"{bridge} Another one in this area — one requirement is unfinished. How would you meet it, and what would you verify first?"
            else:
                spoken = f"{bridge} Let's try a different angle in {section}. Pick another system or component — how does data move through it?"
        elif clarifying:
            base_ask = asked_line or "how that part of your system behaves on one concrete input"
            spoken = (
                f"No problem — I'll make it clearer. "
                f"In plain words: {base_ask[:160].rstrip('.?')}. "
                f"Take one concrete example from your work and walk me through what happens first."
            )
            spoken = _short_spoken(spoken, max_sentences=3)
        elif next_action == "MOVE_NEXT_TOPIC":
            seed = str(payload.get("plannedPrompt") or payload.get("nextSeed") or "").strip()
            if seed and not has_behavioral_drift(seed) and seed.lower() not in asked_line.lower():
                spoken = _short_spoken(f"Alright — shifting slightly. {seed}")
            else:
                spoken = "Alright — different angle. On one concrete input, what happens next in that path?"
        elif next_action == "PIVOT_HARDER":
            spoken = "Okay. Suppose traffic jumps 10x — what fails first, and what would you change?"
        elif next_action == "GIVE_HINT":
            spoken = "Start from one input entering the system. What is the very next step it hits?"
        else:
            claim = str(evaluation.get("target_claim") or "").strip()
            short_claim = claim if claim and len(claim.split()) <= 8 else ""
            if short_claim and short_claim.lower() not in candidate_line[:60].lower():
                spoken = f"Okay — on {short_claim}, how does that step actually work end to end?"
            else:
                spoken = "Okay. Walk me through that path on one concrete input — what happens first?"

    return {
        "conductor": {
            "spoken_line": spoken,
            "hint": hint,
        }
    }


def run_technical_turn(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute one Shadow Evaluator + Conductor turn for a live technical interview."""
    state: TechnicalTurnState = {"payload": payload}
    state.update(_shadow_evaluator_node(state))
    state.update(_conductor_node(state))
    evaluation = state["evaluation"]
    conductor = state["conductor"]
    next_section = str(payload.get("nextSection") or "")
    force_transition = bool(payload.get("forceTransition"))
    next_action = evaluation["next_action"]

    # Leave on hard clock, soft wrap + MOVE_NEXT, or honest opt-out only when section time is up.
    wrap_up_section = bool(payload.get("wrapUpSection"))
    outcome = str(state.get("outcome") or "")
    honest_pass = outcome in {"polite_opt_out", "conceptual_pass"}
    leave = (
        force_transition
        or (honest_pass and (force_transition or wrap_up_section))
        or (wrap_up_section and next_action == "MOVE_NEXT_TOPIC" and not honest_pass)
    )
    if leave:
        api_action = "advance" if next_section else "finish"
    else:
        api_action = "stay"

    return {
        "sectionName": str(payload.get("section") or ""),
        "prompt": conductor["spoken_line"],
        "action": api_action,
        "hint": conductor.get("hint", ""),
        "clarifying": bool(state.get("clarifying")),
        "outcome": outcome or None,
        "rubricNote": evaluation.get("rubric_note", ""),
        "topicSummary": evaluation.get("topic_summary", ""),
        "signalDetected": evaluation.get("signal_detected", ""),
        "score": evaluation.get("score", 3),
    }
