import { useEffect, useState } from "react";
import { apiUrl } from "../apiBase";

const PILLS = [
    { id: "behavioral", label: "Behavioral" },
    { id: "technical", label: "Technical" },
    { id: "coding", label: "Coding" },
    { id: "system_design", label: "System design" },
    { id: "hr", label: "HR" },
    { id: "mixed", label: "Mixed" },
];

function MinutesField({ value, onChange }: { value: number; onChange: (value: number) => void }) {
    const [text, setText] = useState(String(value));
    const [focused, setFocused] = useState(false);
    useEffect(() => {
        if (!focused) {
            setText(String(value));
        }
    }, [focused, value]);
    return (
        <input
            type="number"
            min={10}
            value={focused ? text : String(value)}
            onFocus={() => {
                setFocused(true);
                setText(String(value));
            }}
            onChange={(event) => {
                const typed = event.target.value;
                setText(typed);
                const next = Number(typed);
                if (Number.isFinite(next) && next >= 10) {
                    onChange(next);
                }
            }}
            onBlur={() => {
                setFocused(false);
                const next = Number(text);
                const minutes = Number.isFinite(next) && next >= 10 ? Math.round(next) : Math.max(10, value);
                onChange(minutes);
                setText(String(minutes));
            }}
        />
    );
}

export function SessionLauncherCard(props: {
    interviewType: string;
    onType: (value: string) => void;
    codingLanguage: string;
    onCodingLanguage: (value: string) => void;
    company: string;
    onCompany: (value: string) => void;
    role: string;
    onRole: (value: string) => void;
    mode: "job" | "skill";
    onMode: (value: "job" | "skill") => void;
    skills: string;
    onSkills: (value: string) => void;
    description: string;
    onDescription: (value: string) => void;
    materials: string;
    onMaterials: (value: string) => void;
    resumeName: string;
    onResume: (file: File | null) => void;
    experienceLevel: string;
    onExperience: (value: string) => void;
    persona: string;
    onPersona: (value: string) => void;
    practiceMode: string;
    onPractice: (value: string) => void;
    difficulty: string;
    onDifficulty: (value: string) => void;
    durationMinutes: number;
    onMinutes: (value: number) => void;
    pending: boolean;
    onPrepare: () => void;
    api: (input: string, init?: RequestInit) => Promise<Response>;
}) {
    const [companies, setCompanies] = useState<string[]>([]);
    const [open, setOpen] = useState(props.mode === "skill" || Boolean(props.description.trim() || props.materials.trim() || props.resumeName));
    const [companyFocus, setCompanyFocus] = useState(false);
    useEffect(() => {
        void props.api(apiUrl("/api/v1/interviews/companies")).then(async (response) => {
            if (response.ok) {
                setCompanies(await response.json() as string[]);
            }
        });
    }, [props.api]);
    useEffect(() => {
        if (props.mode === "skill" || props.description.trim() || props.materials.trim() || props.resumeName) {
            setOpen(true);
        }
    }, [props.mode, props.description, props.materials, props.resumeName]);
    const matches = props.company.trim().length < 1 ? [] : companies.filter((name) => name.toLowerCase().includes(props.company.trim().toLowerCase())).slice(0, 6);
    const skillMode = props.mode === "skill";
    return (
        <section className="launcher">
            <h2>{skillMode ? "Skill Practice Session" : "New Interview Session"}</h2>
            {skillMode ? (
                <p className="launcher-note">Introduction, then concepts on the skills you name. No interview-type rounds.</p>
            ) : (
                <div className="pills">
                    {PILLS.map((pill) => (
                        <button key={pill.id} type="button" className={props.interviewType === pill.id ? "pill on" : "pill"} onClick={() => props.onType(pill.id)}>{pill.label}</button>
                    ))}
                </div>
            )}
            {!skillMode && props.interviewType === "coding" ? (
                <div className="language-choice">
                    <p>Which language do you want to code in?</p>
                    <div className="pills">
                        {[
                            { id: "cpp", label: "C++" },
                            { id: "python", label: "Python" },
                            { id: "typescript", label: "TypeScript" },
                            { id: "c", label: "C" },
                        ].map((language) => (
                            <button key={language.id} type="button" className={props.codingLanguage === language.id ? "pill on" : "pill"} onClick={() => props.onCodingLanguage(language.id)}>{language.label}</button>
                        ))}
                    </div>
                </div>
            ) : null}
            <div className="launcher-fields">
                {skillMode ? (
                    <label className="company-field">
                        Skills
                        <input value={props.skills} placeholder="JavaScript, React, System design basics" onChange={(event) => props.onSkills(event.target.value)} />
                    </label>
                ) : (
                    <>
                        <label className="company-field">
                            Company
                            <input
                                value={props.company}
                                placeholder="Search a company, or type one"
                                onFocus={() => setCompanyFocus(true)}
                                onBlur={() => window.setTimeout(() => setCompanyFocus(false), 150)}
                                onChange={(event) => props.onCompany(event.target.value)}
                            />
                            {companyFocus && matches.length > 0 ? (
                                <ul className="suggest">
                                    {matches.map((name) => (
                                        <li key={name}><button type="button" onMouseDown={(event) => event.preventDefault()} onClick={() => props.onCompany(name)}>{name}</button></li>
                                    ))}
                                </ul>
                            ) : null}
                        </label>
                        <label>
                            Role
                            <input value={props.role} onChange={(event) => props.onRole(event.target.value)} />
                        </label>
                    </>
                )}
            </div>
            {skillMode || open ? (
                <div className="materials">
                    {!skillMode ? (
                        <>
                            <label>
                                Job description
                                <textarea
                                    rows={5}
                                    value={props.description}
                                    placeholder="Paste the job description, or add several practice questions from Question Banks."
                                    onChange={(event) => props.onDescription(event.target.value)}
                                />
                            </label>
                            <label>
                                Notes for this interview
                                <textarea rows={3} value={props.materials} placeholder="Extra topics, constraints, or Whisper name hints." onChange={(event) => props.onMaterials(event.target.value)} />
                            </label>
                        </>
                    ) : (
                        <label>
                            Focus notes (optional)
                            <textarea rows={3} value={props.materials} placeholder="Optional topics or examples you want covered." onChange={(event) => props.onMaterials(event.target.value)} />
                        </label>
                    )}
                    <label>
                        Resume{skillMode ? " (optional, used to personalize questions)" : props.interviewType === "technical" ? " (needed for a technical round)" : ""}
                        <input type="file" accept=".txt,.md,.pdf,text/plain,application/pdf" onChange={(event) => props.onResume(event.target.files?.[0] ?? null)} />
                    </label>
                    {props.resumeName ? <p>{props.resumeName} is ready.</p> : null}
                    <div className="launcher-fields">
                        <label>
                            Experience
                            <select value={props.experienceLevel} onChange={(event) => props.onExperience(event.target.value)}>
                                <option value="entry">Entry</option>
                                <option value="mid">Mid</option>
                                <option value="senior">Senior</option>
                            </select>
                        </label>
                        <label>
                            Minutes
                            <MinutesField value={props.durationMinutes} onChange={props.onMinutes} />
                        </label>
                        <label>
                            Interviewer
                            <select value={props.persona} onChange={(event) => props.onPersona(event.target.value)}>
                                <option value="coach">Friendly coach</option>
                                <option value="recruiter">Neutral recruiter</option>
                                <option value="bar_raiser">Bar raiser</option>
                            </select>
                        </label>
                        <label>
                            Practice
                            <select value={props.practiceMode} onChange={(event) => props.onPractice(event.target.value)}>
                                <option value="coach">Coach mode</option>
                                <option value="real">Real mode</option>
                            </select>
                        </label>
                        <label>
                            Difficulty
                            <select value={props.difficulty} onChange={(event) => props.onDifficulty(event.target.value)}>
                                <option value="easy">Easy</option>
                                <option value="medium">Medium</option>
                                <option value="hard">Hard</option>
                            </select>
                        </label>
                    </div>
                </div>
            ) : null}
            <div className="launcher-foot">
                <button
                    type="button"
                    className="drawer"
                    onClick={() => props.onMode(skillMode ? "job" : "skill")}
                >
                    {skillMode ? "Practice for a company" : "Practice a skill instead"}
                </button>
                {!skillMode ? (
                    <button type="button" className="drawer" onClick={() => setOpen((value) => !value)}>{open ? "Hide materials" : "Add a job description or resume"}</button>
                ) : null}
                <button type="button" className="prepare" disabled={props.pending} onClick={props.onPrepare}>{props.pending ? "Preparing your interview…" : "Prepare Room →"}</button>
            </div>
        </section>
    );
}
