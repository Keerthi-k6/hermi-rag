export type AnswerSegment = { type: "text"; text: string } | { type: "citation"; marker: string };

const MARKER_GROUP = /\[([DS]\d+(?:\s*,\s*[DS]\d+)*)\]/g;

/** Splits answer text around markers such as [D1], [S1] and [D1, D2]. */
export function splitCitations(text: string): AnswerSegment[] {
  const segments: AnswerSegment[] = [];
  let start = 0;
  for (const match of text.matchAll(MARKER_GROUP)) {
    if (match.index > start) segments.push({ type: "text", text: text.slice(start, match.index) });
    for (const marker of (match[1] ?? "").split(",")) {
      segments.push({ type: "citation", marker: marker.trim() });
    }
    start = match.index + match[0].length;
  }
  if (start < text.length) segments.push({ type: "text", text: text.slice(start) });
  return segments;
}
