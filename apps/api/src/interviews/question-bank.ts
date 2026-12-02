import { spawn } from "node:child_process";
import { join } from "node:path";

export type BankQuestion = {
    company: string;
    question: string;
    url: string;
    type: string;
    round: string;
    frequency: string;
    lastAsked: string;
};

export type QuestionBankResult = {
    source: string;
    sourceUrl: string;
    datasetUrl: string;
    total: number;
    companies: string[];
    rounds: string[];
    questions: BankQuestion[];
};

export type QuestionBankQuery = {
    company?: string;
    q?: string;
    round?: string;
    limit?: number;
    offset?: number;
};

function serviceDir() {
    const fromEnv = process.env.PRACTICE_ROOM_AI_SERVICE?.trim();
    if (fromEnv) {
        return fromEnv;
    }
    return join(__dirname, "..", "..", "..", "ai-service");
}

export function searchQuestionBank(query: QuestionBankQuery = {}): Promise<QuestionBankResult> {
    return new Promise((resolve) => {
        const empty: QuestionBankResult = {
            source: "Land the Lab",
            sourceUrl: "https://landthelab.com",
            datasetUrl: "https://raw.githubusercontent.com/landthelab123/ai-lab-interview-questions/main/data/questions.csv",
            total: 0,
            companies: [],
            rounds: [],
            questions: [],
        };
        const child = spawn("python", ["question_bank.py", JSON.stringify(query)], { cwd: serviceDir() });
        let stdout = "";
        child.stdout.on("data", (chunk) => { stdout += chunk; });
        child.on("error", () => resolve(empty));
        child.on("close", (code) => {
            if (code !== 0) {
                resolve(empty);
                return;
            }
            try {
                resolve(JSON.parse(stdout) as QuestionBankResult);
            } catch {
                resolve(empty);
            }
        });
    });
}
