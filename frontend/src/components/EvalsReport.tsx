import { MODE_LABELS, formatCount, formatValue, humanize } from "../lib/format";
import { isObject, type JsonObject } from "../lib/validate";
import { RETRIEVAL_MODES } from "../types/api";
import { MockLabel } from "./MockLabel";

// The report is written by the eval runner and its shape may grow, so every level is checked here
// and top-level keys this page does not know are shown as JSON.
const KNOWN_KEYS = ["generated_at", "llm", "splits", "retrieval", "end_to_end", "not_measured"];
const SPLIT_ORDER = ["dev", "heldout"];
const RETRIEVAL_METRICS = ["recall_at_5", "mrr_at_5"];
const LABELS: Record<string, string> = {
  dev: "Dev",
  heldout: "Held-out",
  recall_at_5: "Recall@5",
  mrr_at_5: "MRR@5",
};

const label = (key: string): string => LABELS[key] ?? humanize(key);
const asObject = (value: unknown): JsonObject => (isObject(value) ? value : {});

/** Preferred keys first, then any others in the order they appear. */
function orderedKeys(preferred: readonly string[], found: string[]): string[] {
  return [...new Set([...preferred.filter((key) => found.includes(key)), ...found])];
}

interface Measurement {
  value: unknown;
  n: unknown;
  reason: string | null;
}

/** Accepts `{value, n, reason}` or a bare value. */
function readMeasurement(raw: unknown): Measurement {
  if (!isObject(raw)) return { value: raw, n: null, reason: null };
  return { value: raw.value, n: raw.n, reason: typeof raw.reason === "string" ? raw.reason : null };
}

function formatMetric(value: unknown): string {
  if (typeof value === "number") return Number.isInteger(value) ? formatCount(value) : value.toFixed(3);
  return formatValue(value);
}

function MetricCell({ measurement, fallbackReason }: { measurement: Measurement; fallbackReason: string | null }) {
  const { value, n } = measurement;
  if (value === null || value === undefined) {
    return (
      <td className="not-measured">
        not measured
        <small>{measurement.reason ?? fallbackReason ?? "The report gives no reason."}</small>
      </td>
    );
  }
  return (
    <td className="numeric">
      {formatMetric(value)}
      {typeof n === "number" && <small>n = {formatCount(n)}</small>}
    </td>
  );
}

export function EvalsReport({ report }: { report: JsonObject }) {
  const llm = asObject(report.llm);
  const splits = asObject(report.splits);
  const retrieval = asObject(report.retrieval);
  const endToEnd = asObject(report.end_to_end);
  const notMeasured = (Array.isArray(report.not_measured) ? report.not_measured : [])
    .filter(isObject)
    .map((item) => ({ metric: formatValue(item.metric), reason: formatValue(item.reason ?? "No reason given") }));
  const other = Object.entries(report).filter(([key]) => !KNOWN_KEYS.includes(key));

  /** Looks a gap up by its most specific name first, for example `retrieval.dense`, then `dense`. */
  function reasonFor(...names: string[]): string | null {
    for (const name of names) {
      const entry = notMeasured.find(({ metric }) => metric === name);
      if (entry) return entry.reason;
    }
    return null;
  }

  const splitKeys = (sections: unknown[]): string[] =>
    orderedKeys(SPLIT_ORDER, [
      ...Object.keys(splits),
      ...sections.flatMap((section) => Object.keys(asObject(section))),
    ]);

  const retrievalSplits = splitKeys(Object.values(retrieval));
  const retrievalModes = [...new Set([...RETRIEVAL_MODES, ...Object.keys(retrieval)])];
  const retrievalMetrics = orderedKeys(RETRIEVAL_METRICS, [
    ...RETRIEVAL_METRICS,
    ...Object.values(retrieval)
      .flatMap((mode) => Object.values(asObject(mode)))
      .flatMap((scores) => Object.keys(asObject(scores)))
      .filter((key) => key !== "n" && key !== "reason"),
  ]);

  const endToEndSplits = splitKeys([endToEnd]);
  const endToEndMetrics = [
    ...new Set(Object.values(endToEnd).flatMap((metrics) => Object.keys(asObject(metrics)))),
  ];

  return (
    <>
      {llm.is_mock === true && <MockLabel />}
      <dl className="stats">
        <div>
          <dt>Generated</dt>
          <dd>{report.generated_at ? formatValue(report.generated_at) : "Not reported"}</dd>
        </div>
        <div>
          <dt>Model</dt>
          <dd>{[llm.provider, llm.model].filter(Boolean).map(formatValue).join(" / ") || "Not reported"}</dd>
        </div>
        {Object.entries(splits).map(([split, details]) => (
          <div key={split}>
            <dt>{label(split)} split</dt>
            <dd>
              {isObject(details)
                ? Object.entries(details)
                    .map(([key, value]) => `${humanize(key)}: ${formatValue(value)}`)
                    .join(", ")
                : formatValue(details)}
            </dd>
          </div>
        ))}
      </dl>

      <section aria-labelledby="retrieval-title">
        <h3 id="retrieval-title">Retrieval by mode</h3>
        {Object.keys(retrieval).length === 0 || retrievalSplits.length === 0 ? (
          <p className="empty">not measured. {reasonFor("retrieval") ?? "The report has no retrieval results."}</p>
        ) : (
          <div className="table-scroll" tabIndex={0} role="group" aria-label="Retrieval results">
            <table>
              <thead>
                <tr>
                  <th scope="col">Mode</th>
                  {retrievalSplits.flatMap((split) =>
                    retrievalMetrics.map((metric) => (
                      <th key={`${split}.${metric}`} scope="col">
                        {label(split)} {label(metric)}
                      </th>
                    )),
                  )}
                </tr>
              </thead>
              <tbody>
                {retrievalModes.map((mode) => (
                  <tr key={mode}>
                    <th scope="row">{(MODE_LABELS as Record<string, string>)[mode] ?? humanize(mode)}</th>
                    {retrievalSplits.flatMap((split) => {
                      const modeResult = asObject(retrieval[mode]);
                      const scores = asObject(modeResult[split]);
                      const inherited = [scores.reason, modeResult.reason].find((reason) => typeof reason === "string");
                      return retrievalMetrics.map((metric) => {
                        const measurement = readMeasurement(scores[metric]);
                        return (
                          <MetricCell
                            key={`${split}.${metric}`}
                            measurement={{ ...measurement, n: measurement.n ?? scores.n }}
                            fallbackReason={
                              typeof inherited === "string"
                                ? inherited
                                : reasonFor(
                                    `retrieval.${mode}.${split}.${metric}`,
                                    `retrieval.${mode}.${split}`,
                                    `retrieval.${mode}`,
                                    mode,
                                    metric,
                                    "retrieval",
                                  )
                            }
                          />
                        );
                      });
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="end-to-end-title">
        <h3 id="end-to-end-title">End to end</h3>
        {endToEndMetrics.length === 0 ? (
          <p className="empty">not measured. {reasonFor("end_to_end") ?? "The report has no end-to-end results."}</p>
        ) : (
          <div className="table-scroll" tabIndex={0} role="group" aria-label="End-to-end results">
            <table>
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  {endToEndSplits.map((split) => (
                    <th key={split} scope="col">
                      {label(split)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {endToEndMetrics.map((metric) => (
                  <tr key={metric}>
                    <th scope="row">{label(metric)}</th>
                    {endToEndSplits.map((split) => (
                      <MetricCell
                        key={split}
                        measurement={readMeasurement(asObject(endToEnd[split])[metric])}
                        fallbackReason={reasonFor(
                          `end_to_end.${split}.${metric}`,
                          `end_to_end.${metric}`,
                          `${split}.${metric}`,
                          metric,
                          "end_to_end",
                        )}
                      />
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {notMeasured.length > 0 && (
        <section aria-labelledby="not-measured-title">
          <h3 id="not-measured-title">Not measured</h3>
          <dl className="gaps">
            {notMeasured.map(({ metric, reason }, index) => (
              <div key={index}>
                <dt>{metric}</dt>
                <dd>{reason}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {other.length > 0 && (
        <details>
          <summary>Other data in the report</summary>
          <pre tabIndex={0}>{JSON.stringify(Object.fromEntries(other), null, 2)}</pre>
        </details>
      )}
    </>
  );
}
