export type InterviewMode = "job" | "skill";
export type InterviewType=
 | "coding"
 | "technical"
 | "behavioral"
 | "system_design"
 | "hr"
 | "mixed"
 | "skill";

export type ExperienceLevel = "entry" | "mid" | "senior";

export type Difficulty = "easy" | "medium" | "hard";
export type CodingLanguage = "cpp" | "python" | "typescript" | "c";
export type InterviewerPersona = "coach" | "recruiter" | "bar_raiser";
export type PracticeMode = "coach" | "real";
export type JobContent={
    company: string;
    role: string;
    description: string;
    url?: string;
    materials?: string;
};
export type JobInterviewInput={
    mode: "job";
    company: string;
    role: string;
    description: string;
    url?:string;
    round?:string;
    interviewType: InterviewType;
    experienceLevel: ExperienceLevel;
    difficulty: Difficulty;
    durationMinutes: number;
    focusAreas?: string[];
    resume?: string;
    materials?: string;
    persona?: InterviewerPersona;
    practiceMode?: PracticeMode;
    codingLanguage?: CodingLanguage;
};
export type SkillInterviewInput={
    mode: "skill";
    skills: string[];
    /** Always treated as skill round; ignored if present. */
    interviewType?: InterviewType;
    experienceLevel: ExperienceLevel;
    difficulty: Difficulty;
    durationMinutes: number;
    focusAreas?: string[];
    resume?: string;
    materials?: string;
    persona?: InterviewerPersona;
    practiceMode?: PracticeMode;
}
export type InterviewStatus= "draft" | "preparing" | "ready" | "live" | "completed" | "report_ready" | "failed";
export type SessionEvent="prepare"| "plan_ready" | "start"| "end" | "report_ready" | "fail";

export type InterviewConfiguration={
    mode: InterviewMode;
    interviewType: InterviewType;
    experienceLevel: ExperienceLevel;
    difficulty: Difficulty;
    durationMinutes: number;
    skills: string[];
    focusAreas: string[];
    round?: string;
    job?: JobContent;
    resume?: string;
    materials?: string;
    persona: InterviewerPersona;
    practiceMode: PracticeMode;
    codingLanguage?: CodingLanguage;
}
export type PublicPlatform="leetcode" | "glassdoor" | "geeksforgeeks"| "medium"| "reddit"| "linkedin" | "AmbitionBox" | "ziprecruiter" | "stackoverflow" | "github" | "IGotAnOffer" | "Blind"| "CareerCup" | "company_site" | "supplied";
export type ResearchSource={
    platform: PublicPlatform;
    title: string;
    url: string;
    excerpt: string;
};
export type ResearchQuery={
    platform: PublicPlatform;
    query: string;
}
export type PlanQuestion={
    prompt: string;
    rubric: string;
    sourceUrls: string[];
    followUpPrompt?: string;
};
export type PlanSection={
    name: string;
    minutes: number;
    questions: PlanQuestion[];
};
export type InterviewPlan={
    title: string;
    totalMinutes: number;
    sections: PlanSection[];
    sourceUrls: string[];
    introMinutes?: number;
};
export type ScoreConfidence = "low" | "high"

export type FeedbackCriterionName=
| "technical_accuracy"
| "problem_solving"
| "communication_clarity"
| "answer_relevance"
|"completeness";

export type FeedbackCriterion={
    name: FeedbackCriterionName;
    score: number;
    evidence: string;
    explanation: string;
    confidence: ScoreConfidence;
};

export type ScoreFigure={
    name: string;
    score: number;
    detail: string;
    needsWork: boolean;
};

export type QuestionScore={
    prompt: string;
    score: number;
    note: string;
    worked?: string;
    missing?: string;
    action?: string;
    honestPass?: boolean;
};

export type TurnMeasure={
    prompt: string;
    wpm: number;
    thinkSeconds: number;
    seconds: number;
    action: string;
};

export type InterviewFeedback={
    overallScore: number;
    criteria: FeedbackCriterion[];
    strengths: string[];
    improvements:string[];
    practiceTopics: string[];
    content?: ScoreFigure[];
    delivery?: ScoreFigure[];
    presence?: ScoreFigure[];
    questions?: QuestionScore[];
    idealAnswer?: string;
    focus?: string[];
    pillars?: ScoreFigure[];
    turns?: TurnMeasure[];
    brushUp?: string[];
}