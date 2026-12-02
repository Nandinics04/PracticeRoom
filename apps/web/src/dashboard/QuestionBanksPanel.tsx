import { useEffect, useMemo, useState } from "react";
import { apiUrl } from "../apiBase";

export type BankQuestion = {
    company: string;
    question: string;
    url: string;
    type: string;
    round: string;
    frequency: string;
    lastAsked: string;
};

type BankResponse = {
    source: string;
    sourceUrl: string;
    datasetUrl: string;
    total: number;
    companies: string[];
    rounds: string[];
    questions: BankQuestion[];
};

function roundLabel(round: string) {
    if (!round) {
        return "Interview";
    }
    return round.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function mapBankRoundToInterviewType(round: string): string {
    const key = round.toLowerCase();
    if (key.includes("coding") || key === "oa") {
        return "coding";
    }
    if (key.includes("system") || key.includes("ml_design") || key.includes("ai_system")) {
        return "system_design";
    }
    if (key.includes("values") || key.includes("recruiter") || key.includes("behavioral") || key.includes("hiring_manager")) {
        return "behavioral";
    }
    return "technical";
}

export function bankQuestionLine(item: BankQuestion) {
    const round = roundLabel(item.round || item.type);
    return item.url
        ? `• ${item.question.trim()} (${round})\n  ${item.url}`
        : `• ${item.question.trim()} (${round})`;
}

export function descriptionHasBankQuestion(description: string, item: BankQuestion) {
    const needle = item.question.trim().toLowerCase();
    return needle.length > 0 && description.toLowerCase().includes(needle);
}

export function appendBankQuestionToDescription(current: string, item: BankQuestion) {
    const question = item.question.trim();
    if (!question) {
        return current;
    }
    if (descriptionHasBankQuestion(current, item)) {
        return current;
    }
    const entry = bankQuestionLine(item);
    const trimmed = current.trim();
    if (!trimmed) {
        return `Practice questions for ${item.company || "this company"}:\n\n${entry}`;
    }
    return `${trimmed}\n\n${entry}`;
}

export function removeBankQuestionFromDescription(current: string, item: BankQuestion) {
    const needle = item.question.trim().toLowerCase();
    if (!needle) {
        return current;
    }
    const blocks = current.split(/\n\s*\n/);
    const kept = blocks.filter((block) => {
        const text = block.trim();
        if (!text) {
            return false;
        }
        if (!text.startsWith("• ")) {
            return true;
        }
        return !text.toLowerCase().includes(needle);
    });
    const next = kept.join("\n\n").trim();
    if (/^Practice questions for .+?:$/i.test(next)) {
        return "";
    }
    return next;
}

export function clearBankQuestionsFromDescription(current: string) {
    const blocks = current.split(/\n\s*\n/);
    const kept = blocks.filter((block) => {
        const text = block.trim();
        return text && !text.startsWith("• ");
    }).filter((block) => !/^Practice questions for .+?:$/i.test(block.trim()));
    return kept.join("\n\n").trim();
}

export function QuestionBanksPanel(props: {
    api: (input: string, init?: RequestInit) => Promise<Response>;
    description: string;
    onAdd: (item: BankQuestion) => void;
    onRemove: (item: BankQuestion) => void;
    onClear: () => void;
    onOpenLauncher: () => void;
}) {
    const [company, setCompany] = useState("");
    const [round, setRound] = useState("");
    const [q, setQ] = useState("");
    const [draftQ, setDraftQ] = useState("");
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [data, setData] = useState<BankResponse | null>(null);
    const [flash, setFlash] = useState("");

    useEffect(() => {
        const timer = window.setTimeout(() => setQ(draftQ.trim()), 280);
        return () => window.clearTimeout(timer);
    }, [draftQ]);

    useEffect(() => {
        let cancelled = false;
        setLoading(true);
        setError("");
        const params = new URLSearchParams();
        if (company.trim()) {
            params.set("company", company.trim());
        }
        if (round.trim()) {
            params.set("round", round.trim());
        }
        if (q.trim()) {
            params.set("q", q.trim());
        }
        params.set("limit", "48");
        void props.api(`${apiUrl("/api/v1/interviews/question-bank")}?${params.toString()}`).then(async (response) => {
            if (cancelled) {
                return;
            }
            if (!response.ok) {
                setError("Could not load the public question bank.");
                setData(null);
                setLoading(false);
                return;
            }
            const next = await response.json() as BankResponse;
            setData(next);
            setLoading(false);
        }).catch(() => {
            if (!cancelled) {
                setError("Could not load the public question bank.");
                setData(null);
                setLoading(false);
            }
        });
        return () => {
            cancelled = true;
        };
    }, [company, round, q, props.api]);

    const companyOptions = useMemo(() => data?.companies ?? [], [data]);
    const roundOptions = useMemo(() => data?.rounds ?? [], [data]);
    const matches = company.trim().length < 1
        ? []
        : companyOptions.filter((name) => name.toLowerCase().includes(company.trim().toLowerCase())).slice(0, 8);
    const addedCount = useMemo(() => {
        const lines = props.description.split("\n").map((line) => line.trim()).filter((line) => line.startsWith("• "));
        return lines.length;
    }, [props.description]);

    function addItem(item: BankQuestion) {
        if (descriptionHasBankQuestion(props.description, item)) {
            setFlash("Already in your job description.");
            return;
        }
        props.onAdd(item);
        setFlash(`Added. ${addedCount + 1} in job description.`);
    }

    function removeItem(item: BankQuestion) {
        props.onRemove(item);
        setFlash(addedCount <= 1 ? "Removed from job description." : `Removed. ${addedCount - 1} left in job description.`);
    }

    return (
        <section className="banks">
            <header className="banks-head">
                <div>
                    <h2>Question Banks</h2>
                    <p className="studio-quiet">
                        Browse public reported questions from{" "}
                        <a href={data?.sourceUrl || "https://landthelab.com"} target="_blank" rel="noreferrer">
                            {data?.source || "Land the Lab"}
                        </a>
                        . Add as many as you want into the job description, then prepare the room.
                    </p>
                </div>
                <p className="banks-count">{loading ? "Loading…" : `${data?.total ?? 0} match${(data?.total ?? 0) === 1 ? "" : "es"}`}</p>
            </header>

            <div className="banks-filters">
                <label className="company-field">
                    Company
                    <input
                        value={company}
                        placeholder="Search a company"
                        list="bank-companies"
                        onChange={(event) => setCompany(event.target.value)}
                    />
                    <datalist id="bank-companies">
                        {companyOptions.map((name) => (
                            <option key={name} value={name} />
                        ))}
                    </datalist>
                    {matches.length > 0 && company.trim() && !companyOptions.some((name) => name.toLowerCase() === company.trim().toLowerCase()) ? (
                        <ul className="suggest">
                            {matches.map((name) => (
                                <li key={name}>
                                    <button type="button" onMouseDown={(event) => event.preventDefault()} onClick={() => setCompany(name)}>
                                        {name}
                                    </button>
                                </li>
                            ))}
                        </ul>
                    ) : null}
                </label>
                <label>
                    Round
                    <select value={round} onChange={(event) => setRound(event.target.value)}>
                        <option value="">All rounds</option>
                        {roundOptions.map((name) => (
                            <option key={name} value={name}>{roundLabel(name)}</option>
                        ))}
                    </select>
                </label>
                <label>
                    Search
                    <input
                        value={draftQ}
                        placeholder="Keyword in the question"
                        onChange={(event) => setDraftQ(event.target.value)}
                    />
                </label>
            </div>

            {error ? <p className="studio-error">{error}</p> : null}
            {flash ? <p className="banks-flash">{flash}</p> : null}

            {!loading && (data?.questions.length ?? 0) === 0 ? (
                <p className="studio-quiet brush-empty">No questions for that filter. Try another company or clear the search.</p>
            ) : (
                <ul className="banks-list">
                    {(data?.questions ?? []).map((item) => {
                        const added = descriptionHasBankQuestion(props.description, item);
                        return (
                            <li key={`${item.company}-${item.url || item.question}`} className={added ? "banks-item added" : "banks-item"}>
                                <div className="banks-copy">
                                    <p className="banks-question">{item.question}</p>
                                    <p className="banks-meta">
                                        <span>{item.company}</span>
                                        <span>{roundLabel(item.round || item.type)}</span>
                                        {item.lastAsked ? <span>Last asked {item.lastAsked}</span> : null}
                                        {item.frequency ? <span>{item.frequency}</span> : null}
                                    </p>
                                </div>
                                <div className="banks-actions">
                                    {item.url ? (
                                        <a className="banks-link" href={item.url} target="_blank" rel="noreferrer">
                                            Source
                                        </a>
                                    ) : null}
                                    {added ? (
                                        <button type="button" className="banks-remove" onClick={() => removeItem(item)}>
                                            Remove
                                        </button>
                                    ) : (
                                        <button type="button" className="brush-practice" onClick={() => addItem(item)}>
                                            Add
                                        </button>
                                    )}
                                </div>
                            </li>
                        );
                    })}
                </ul>
            )}

            <footer className="banks-tray">
                <p>
                    {addedCount > 0
                        ? `${addedCount} question${addedCount === 1 ? "" : "s"} in your job description.`
                        : "Add questions here — they stack into the job description."}
                </p>
                <div className="banks-tray-actions">
                    <button type="button" className="banks-remove" disabled={addedCount === 0} onClick={() => { props.onClear(); setFlash("Cleared bank questions from job description."); }}>
                        Clear all
                    </button>
                    <button type="button" className="brush-practice" disabled={addedCount === 0} onClick={props.onOpenLauncher}>
                        Open launcher
                    </button>
                </div>
            </footer>
        </section>
    );
}
