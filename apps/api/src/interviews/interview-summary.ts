import { brushTopicLabel } from "./brush-topic";
import type { InterviewSession } from "./interview-session";
import type { StoredInterview } from "./session-repository";

function leadingNumber(detail: string | undefined): number | null {
    const match = detail?.match(/[\d.]+/);
    if (!match) {
        return null;
    }
    const value = Number(match[0]);
    return Number.isFinite(value) ? value : null;
}

function brushUpFromTranscript(session: InterviewSession): string[] {
    return session.transcript
        .filter((entry) => entry.answer.trim() && (entry.outcome === "polite_opt_out" || entry.outcome === "conceptual_pass"))
        .map((entry) => brushTopicLabel(entry.prompt, entry.sectionName))
        .filter((prompt, index, all) => prompt && all.indexOf(prompt) === index)
        .slice(0, 6);
}

export function summarizeInterview(id: string, session: InterviewSession): StoredInterview {
    const record = session.toRecord();
    const feedback = record.feedback;
    const pace = feedback?.delivery?.find((row) => row.name === "Speaking pace");
    const think = feedback?.delivery?.find((row) => row.name === "Thinking time");
    const ownership = feedback?.content?.find((row) => row.name === "Ownership language");
    const notes = Boolean(record.config.materials?.trim() || record.config.resume?.trim());
    const company = record.config.job?.company?.trim() ?? "";
    const rawBrush = (feedback?.brushUp && feedback.brushUp.length > 0)
        ? feedback.brushUp
        : brushUpFromTranscript(session);
    const brushUp = rawBrush
        .map((topic) => brushTopicLabel(topic))
        .filter((topic, index, all) => topic && all.indexOf(topic) === index)
        .slice(0, 6);
    return {
        id,
        status: session.status,
        title: session.plan?.title,
        interviewType: session.interviewType,
        overallScore: feedback ? feedback.overallScore : null,
        brushUp,
        wpm: leadingNumber(pace?.detail),
        thinkSeconds: leadingNumber(think?.detail),
        ownership: ownership?.score ?? null,
        pillars: feedback?.pillars?.map((pillar) => ({ name: pillar.name, score: pillar.score })) ?? [],
        company,
        startedAt: session.startedAt,
        source: notes ? "Your notes" : company ? "Company questions" : "Practice template",
    };
}
