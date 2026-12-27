import { useId, type KeyboardEvent, type RefObject } from "react";
import { MODE_LABELS } from "../lib/format";
import { RETRIEVAL_MODES, type RetrievalMode } from "../types/api";

export const MAX_QUESTION_LENGTH = 2000;

export interface Draft {
  question: string;
  mode: RetrievalMode;
  tags: string;
}

interface ComposerProps {
  draft: Draft;
  modes?: readonly RetrievalMode[] | undefined;
  streaming: boolean;
  inputRef?: RefObject<HTMLTextAreaElement>;
  onChange: (draft: Draft) => void;
  onAsk: () => void;
  onStop: () => void;
}

export function Composer({ draft, modes = RETRIEVAL_MODES, streaming, inputRef, onChange, onAsk, onStop }: ComposerProps) {
  const id = useId();
  const remaining = MAX_QUESTION_LENGTH - draft.question.length;

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: Enter confirms a candidate in Japanese, Chinese and Korean input methods.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (!streaming) onAsk();
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        if (!streaming) onAsk();
      }}
    >
      <label htmlFor={`${id}-question`}>Your question</label>
      <textarea
        id={`${id}-question`}
        ref={inputRef}
        rows={2}
        maxLength={MAX_QUESTION_LENGTH}
        value={draft.question}
        aria-describedby={`${id}-hint`}
        onChange={(event) => onChange({ ...draft, question: event.target.value })}
        onKeyDown={handleKeyDown}
      />
      <p id={`${id}-hint`} className="hint">
        {remaining <= 200
          ? `${remaining} characters left.`
          : "Enter to ask, Shift+Enter for a new line. Each question is answered on its own, without earlier messages."}
      </p>
      <div className="composer__controls">
        <div className="field">
          <label htmlFor={`${id}-mode`}>Retrieval mode</label>
          <select
            id={`${id}-mode`}
            value={draft.mode}
            onChange={(event) => {
              const mode = RETRIEVAL_MODES.find((option) => option === event.target.value);
              if (mode) onChange({ ...draft, mode });
            }}
          >
            {modes.map((mode) => (
              <option key={mode} value={mode}>
                {MODE_LABELS[mode]}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--grow">
          <label htmlFor={`${id}-tags`}>Document tags (optional)</label>
          <input
            id={`${id}-tags`}
            type="text"
            value={draft.tags}
            placeholder="storage, streaming"
            autoComplete="off"
            onChange={(event) => onChange({ ...draft, tags: event.target.value })}
          />
        </div>
        {streaming ? (
          <button type="button" className="button button--stop" onClick={onStop}>
            Stop
          </button>
        ) : (
          <button type="submit" className="button button--primary" disabled={!draft.question.trim()}>
            Ask
          </button>
        )}
      </div>
    </form>
  );
}
