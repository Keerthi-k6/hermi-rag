import { formatCount, formatDuration } from "../lib/format";
import type { Answer } from "../types/api";

export function RunStats({ answer }: { answer: Answer }) {
  const { usage } = answer;
  const model = [answer.llm_provider, answer.llm_model].filter(Boolean).join(" / ");
  return (
    <dl className="stats" aria-label="Run details">
      <div>
        <dt>Latency</dt>
        <dd>{formatDuration(answer.latency_ms)}</dd>
      </div>
      <div>
        <dt>Tokens{usage.estimated && " (estimated)"}</dt>
        <dd>
          {formatCount(usage.input_tokens)} in, {formatCount(usage.output_tokens)} out
        </dd>
      </div>
      <div>
        <dt>Retries</dt>
        <dd>{answer.retries}</dd>
      </div>
      <div>
        <dt>Model</dt>
        <dd>{model || "Not reported"}</dd>
      </div>
      {answer.trace_id && (
        <div className="stats__wide">
          <dt>Trace ID</dt>
          <dd>{answer.trace_id}</dd>
        </div>
      )}
    </dl>
  );
}
