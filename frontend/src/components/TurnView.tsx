import { MODE_LABELS, ROUTE_LABELS } from "../lib/format";
import { progressLabel, type Turn } from "../state/chat";
import { AnswerText } from "./AnswerText";
import { MockLabel } from "./MockLabel";
import { Notice } from "./Notice";

interface TurnViewProps {
  turn: Turn;
  evidenceShown: boolean;
  onShowEvidence: () => void;
  onOpenCitation: (marker: string) => void;
  /** Null while another answer is running. */
  onRetry: (() => void) | null;
}

function announcement(turn: Turn): string {
  switch (turn.status) {
    case "streaming":
      return progressLabel(turn);
    case "complete":
      return turn.answer?.refused ? "The question was refused" : "Answer complete";
    case "stopped":
      return "Answer stopped";
    case "error":
      return ""; // The error notice is an alert and announces itself.
  }
}

export function TurnView({ turn, evidenceShown, onShowEvidence, onOpenCitation, onRetry }: TurnViewProps) {
  const { answer } = turn;
  const streaming = turn.status === "streaming";
  const retry = onRetry && { action: { label: "Ask again", onClick: onRetry } };
  const refused = answer?.refused === true;
  const hasEvidence = turn.chunks.length > 0 || turn.sql !== null || turn.trace.length > 0 || answer !== null;
  const body = turn.text && (
    <AnswerText text={turn.text} citations={answer?.citations ?? []} onOpenCitation={onOpenCitation} />
  );

  return (
    <article className="turn" aria-label={`Question: ${turn.question}`}>
      <h2 className="turn__question">{turn.question}</h2>
      <p className="turn__settings">
        {MODE_LABELS[turn.mode]} retrieval
        {turn.tags.length > 0 && <>, only documents tagged {turn.tags.join(" or ")}</>}
      </p>

      {/* aria-busy holds announcements back until the answer is finished, not once per token. */}
      <div className="turn__answer" aria-live="polite" aria-busy={streaming}>
        {refused ? (
          <Notice tone="refusal" title="Not answered">
            {body}
            {answer.refusal_reason && answer.refusal_reason !== turn.text && (
              <p className="refusal-reason">Reason: {answer.refusal_reason}</p>
            )}
          </Notice>
        ) : (
          body
        )}
      </div>

      <p className={streaming ? "turn__progress" : "visually-hidden"} role="status">
        {announcement(turn)}
      </p>

      {turn.status === "stopped" && (
        <Notice tone="info" title="Stopped" {...retry}>
          {turn.text ? "This answer is incomplete." : "You stopped this before an answer arrived."}
        </Notice>
      )}
      {turn.status === "error" && (
        <Notice tone="error" title="The answer failed" {...retry}>
          {turn.error}
          {turn.text && " The text above is incomplete."}
        </Notice>
      )}

      {answer?.is_mock && <MockLabel />}
      {hasEvidence && (
        <p className="turn__footer">
          {turn.route && turn.route !== "refuse" && <span>Looked in: {ROUTE_LABELS[turn.route]}</span>}
          <button type="button" className="link-button" aria-pressed={evidenceShown} onClick={onShowEvidence}>
            Show evidence
          </button>
        </p>
      )}
    </article>
  );
}
