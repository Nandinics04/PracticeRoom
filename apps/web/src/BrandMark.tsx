type BrandMarkProps = {
    className?: string;
    showWordmark?: boolean;
    wordmark?: string;
};

/** PracticeRoom pR logo mark used across gate, studio, live room, and report. */
export function BrandMark({
    className = "brand-mark",
    showWordmark = true,
    wordmark = "practiceRoom",
}: BrandMarkProps) {
    return (
        <span className={className}>
            <img className="brand-logo" src="/pr-logo.svg" alt="" width={28} height={28} />
            {showWordmark ? <span className="brand-word">{wordmark}</span> : null}
        </span>
    );
}
