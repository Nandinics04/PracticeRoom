import { brushTopicLabel } from "./brushTopic";

export function BrushUpChecklist({
    topics,
    done,
    onToggle,
    onPractice,
}: {
    topics: { topic: string; title: string }[];
    done: string[];
    onToggle: (topic: string) => void;
    onPractice: (topic: string) => void;
}) {
    const rows = topics.map((item) => ({
        ...item,
        label: brushTopicLabel(item.topic),
    }));

    return (
        <section className="brush">
            <header className="brush-head">
                <h2>Brush-Up Queue</h2>
                <p className="studio-quiet">Topics you skipped honestly. Check them off as you study, or practice one again.</p>
            </header>
            {rows.length === 0 ? (
                <p className="studio-quiet brush-empty">
                    Empty for now. In a live room, say you don’t know or want to skip — those topics appear here after the report.
                </p>
            ) : (
                <ul className="brush-list">
                    {rows.map((item) => {
                        const checked = done.includes(item.topic);
                        return (
                            <li key={item.topic} className={checked ? "brush-item done" : "brush-item"}>
                                <label className="brush-check">
                                    <input type="checkbox" checked={checked} onChange={() => onToggle(item.topic)} />
                                    <span className="brush-copy">
                                        <span className="brush-topic">{item.label}</span>
                                        <span className="brush-from">{item.title}</span>
                                    </span>
                                </label>
                                <button type="button" className="brush-practice" onClick={() => onPractice(item.topic)}>
                                    Practice
                                </button>
                            </li>
                        );
                    })}
                </ul>
            )}
        </section>
    );
}
