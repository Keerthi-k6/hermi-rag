import { formatDuration, formatValue, humanize } from "../lib/format";
import type { TraceStep } from "../types/api";

const STATUS_LABELS: Record<TraceStep["status"], string> = { ok: "OK", error: "Error", retry: "Retry" };

export function TraceView({ steps }: { steps: TraceStep[] }) {
  if (steps.length === 0) return <p className="empty">No trace steps were reported.</p>;
  return (
    <ol className="trace">
      {steps.map((step, index) => {
        const attributes = Object.entries(step.attributes);
        return (
          <li key={index} className={`trace__step trace__step--${step.status}`}>
            <h3>{humanize(step.name)}</h3>
            <p>
              <span className="trace__status">{STATUS_LABELS[step.status]}</span>{" "}
              <span>{formatDuration(step.duration_ms)}</span>
            </p>
            {attributes.length > 0 && (
              <dl>
                {attributes.map(([key, value]) => (
                  <div key={key}>
                    <dt>{humanize(key)}</dt>
                    <dd>{formatValue(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </li>
        );
      })}
    </ol>
  );
}
