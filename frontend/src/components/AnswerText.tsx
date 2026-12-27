import { splitCitations } from "../lib/citations";
import type { Citation } from "../types/api";

interface AnswerTextProps {
  text: string;
  citations: Citation[];
  onOpenCitation: (marker: string) => void;
}

/** Model output is always rendered as plain text; only citation markers become controls. */
export function AnswerText({ text, citations, onOpenCitation }: AnswerTextProps) {
  const byMarker = new Map(citations.map((citation) => [citation.marker, citation]));
  return (
    <div className="answer-text">
      {splitCitations(text).map((segment, index) => {
        if (segment.type === "text") return <span key={index}>{segment.text}</span>;
        const citation = byMarker.get(segment.marker);
        // While streaming, sources are not known yet, so the marker stays plain text.
        if (!citation) return <span key={index}>[{segment.marker}]</span>;
        return (
          <button
            key={index}
            type="button"
            className={`marker marker--${citation.kind}`}
            aria-label={`Open source ${citation.marker}: ${citation.title}`}
            onClick={() => onOpenCitation(citation.marker)}
          >
            {citation.marker}
          </button>
        );
      })}
    </div>
  );
}
