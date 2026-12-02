import assert from "node:assert/strict";
import { toInterviewConfiguration } from "./configuration.ts";
import { InterviewSession } from "./interview-session.ts";
import { applySessionExpiry } from "./session-expiry.ts";

const config = toInterviewConfiguration({
    mode: "skill",
    skills: ["React"],
    experienceLevel: "mid",
    difficulty: "medium",
    durationMinutes: 30,
});

const ready = InterviewSession.create(config);
ready.ready({
    title: "React",
    totalMinutes: 30,
    sections: [{ name: "Skill concepts", minutes: 27, questions: [{ prompt: "Explain hooks.", rubric: "depth", sourceUrls: [] }] }],
    sourceUrls: [],
    introMinutes: 3,
});
ready.createdAt = new Date(Date.now() - 25 * 60 * 60 * 1000).toISOString();
const readyExpired = applySessionExpiry(ready);
assert.equal(readyExpired.expired, true);
assert.equal(ready.status, "failed");

const live = InterviewSession.create(config);
live.ready({
    title: "React",
    totalMinutes: 30,
    sections: [{ name: "Skill concepts", minutes: 27, questions: [{ prompt: "Explain hooks.", rubric: "depth", sourceUrls: [] }] }],
    sourceUrls: [],
    introMinutes: 3,
});
live.start();
live.startedAt = new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString();
const liveExpired = applySessionExpiry(live);
assert.equal(liveExpired.expired, true);
assert.equal(live.status, "completed");

const active = InterviewSession.create(config);
active.ready({
    title: "React",
    totalMinutes: 30,
    sections: [{ name: "Skill concepts", minutes: 27, questions: [{ prompt: "Explain hooks.", rubric: "depth", sourceUrls: [] }] }],
    sourceUrls: [],
    introMinutes: 3,
});
assert.equal(applySessionExpiry(active).expired, false);
assert.equal(active.status, "ready");

console.log("session expiry ok");
