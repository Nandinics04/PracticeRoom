/** Short, readable brush-up label from a live interviewer prompt. */
export function brushTopicLabel(raw: string, sectionName?: string): string {
    let text = raw
        .replace(/\u0000/g, "")
        .replace(/â€“|â€”|Ã¢â‚¬â€œ|Ã¢â‚¬â€/g, "—")
        .replace(/â€™|Ã¢â‚¬â„¢/g, "'")
        .replace(/â€˜|Ã¢â‚¬Ëœ/g, "'")
        .replace(/â€œ|â€|Ã¢â‚¬Å“|Ã¢â‚¬Â/g, '"')
        .replace(/\s+/g, " ")
        .trim();

    text = text.replace(/^(no problem at all|that makes sense|got it|okay|alright|understood|thanks(?: for letting me know)?)\.?\s*/i, "");
    text = text.replace(/^let'?s (?:move (?:on )?to|shift (?:focus|slightly)(?: to)?)[^.?!]*[.?!]\s*/i, "");
    text = text.replace(/^different question (?:here|in this (?:section|area))[.:—-]?\s*/i, "");

    const question = text.match(/[^.?!]*\?[^.?!]*$/);
    if (question?.[0]) {
        text = question[0].trim();
    }
    if (text.length > 140) {
        text = `${text.slice(0, 137).replace(/\s+\S*$/, "")}…`;
    }
    const label = text || raw.replace(/\s+/g, " ").trim().slice(0, 140);
    const section = sectionName?.trim();
    if (section && section !== "Introduction" && section !== "Greeting" && !label.toLowerCase().startsWith(section.toLowerCase())) {
        return `${section}: ${label}`;
    }
    return label;
}
