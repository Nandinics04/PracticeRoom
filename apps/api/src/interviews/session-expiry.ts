import type { InterviewSession } from "./interview-session";

/** Ready rooms that were never started expire after this. Override with PRACTICE_ROOM_READY_HOURS. */
function readyTtlMs() {
    const hours = Number(process.env.PRACTICE_ROOM_READY_HOURS);
    const safe = Number.isFinite(hours) && hours > 0 ? hours : 24;
    return Math.round(safe * 60 * 60 * 1000);
}

/** Extra time after the planned interview length before a live room is force-closed. */
function liveGraceMs() {
    const minutes = Number(process.env.PRACTICE_ROOM_LIVE_GRACE_MINUTES);
    const safe = Number.isFinite(minutes) && minutes >= 0 ? minutes : 30;
    return Math.round(safe * 60 * 1000);
}

export type ExpiryResult = {
    expired: boolean;
    reason: string;
};

/**
 * Ends or fails abandoned interview rooms.
 * - ready / preparing: expire after ready TTL from createdAt
 * - live: expire after durationMinutes + grace from startedAt
 */
export function applySessionExpiry(session: InterviewSession, now = Date.now()): ExpiryResult {
    const status = session.status;
    if (status === "completed" || status === "report_ready" || status === "failed") {
        return { expired: false, reason: "" };
    }

    if ((status === "ready" || status === "preparing") && session.createdAt) {
        const created = Date.parse(session.createdAt);
        if (Number.isFinite(created) && now > created + readyTtlMs()) {
            try {
                session.fail();
            } catch {
                /* ignore */
            }
            return {
                expired: true,
                reason: "This interview room expired. Prepare a new room to continue.",
            };
        }
    }

    if (status === "live" && session.startedAt) {
        const started = Date.parse(session.startedAt);
        const minutes = Math.max(10, Number(session.toRecord().config.durationMinutes) || 30);
        const deadline = started + minutes * 60 * 1000 + liveGraceMs();
        if (Number.isFinite(started) && now > deadline) {
            try {
                session.end();
            } catch {
                /* ignore */
            }
            return {
                expired: true,
                reason: "This live interview ran past its time and was closed. Open the report or prepare a new room.",
            };
        }
    }

    return { expired: false, reason: "" };
}
