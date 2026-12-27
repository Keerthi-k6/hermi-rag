import { formatScore } from "../lib/format";
import type { Turn } from "../state/chat";
import type { EvidenceTab } from "./EvidencePanel";

interface SourceListProps {
  turn: Turn;
  onOpen: (tab: EvidenceTab, elementId: string) => void;
}

function emptyMessage(turn: Turn): string {
  if (turn.status === "streaming") return "Sources are listed when the answer is complete.";
  if (!turn.answer) return "No sources, because there is no complete answer.";
  if (turn.answer.refused) return "The question was refused, so nothing is cited.";
  return "This answer cites no sources.";
}

export function SourceList({ turn, onOpen }: SourceListProps) {
  const citations = turn.answer?.citations ?? [];
  if (citations.length === 0) return <p className="empty">{emptyMessage(turn)}</p>;

  return (
    <ul className="sources">
      {citations.map((citation) => {
        const chunkShown = turn.chunks.some(({ chunk }) => chunk.id === citation.chunk_id);
        return (
          <li
            key={citation.marker}
            id={`source-${citation.marker}`}
            className={`source source--${citation.kind}`}
            tabIndex={-1}
          >
            <span className="source__marker">{citation.marker}</span>
            <h3>{citation.title}</h3>
            {citation.section && <p className="source__section">Section: {citation.section}</p>}
            {citation.snippet && <blockquote>{citation.snippet}</blockquote>}
            <p className="source__footer">
              {citation.score !== null && <span>Score {formatScore(citation.score)}</span>}
              {chunkShown && (
                <button
                  type="button"
                  className="link-button"
                  onClick={() => onOpen("passages", `passage-${citation.chunk_id}`)}
                >
                  Read the full passage
                </button>
              )}
              {citation.kind === "sql" && turn.sql && (
                <button type="button" className="link-button" onClick={() => onOpen("sql", "sql-result")}>
                  See the query and result
                </button>
              )}
            </p>
          </li>
        );
      })}
    </ul>
  );
}
