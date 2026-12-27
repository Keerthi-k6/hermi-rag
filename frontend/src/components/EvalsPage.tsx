import { useEffect, useState } from "react";
import { fetchEvals, isAbort, toApiError, type ApiError } from "../lib/api";
import type { JsonObject } from "../lib/validate";
import { EvalsReport } from "./EvalsReport";
import { Notice } from "./Notice";

export type EvalsState =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error"; error: ApiError }
  | { status: "ready"; report: JsonObject };

export function EvalsPage() {
  const [state, setState] = useState<EvalsState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    fetchEvals(controller.signal)
      .then((report) => setState(report ? { status: "ready", report } : { status: "missing" }))
      .catch((error: unknown) => {
        if (!isAbort(error)) setState({ status: "error", error: toApiError(error) });
      });
    return () => controller.abort();
  }, [attempt]);

  return <EvalsView state={state} onReload={() => setAttempt((count) => count + 1)} />;
}

export function EvalsView({ state, onReload }: { state: EvalsState; onReload: () => void }) {
  return (
    <main className="evals">
      <h2>Evaluation report</h2>
      {state.status === "loading" && <p role="status">Loading the report</p>}
      {state.status === "missing" && (
        <Notice tone="info" title="No report yet" action={{ label: "Check again", onClick: onReload }}>
          Run the evaluation suite on the backend to create one. Nothing has been measured until then.
        </Notice>
      )}
      {state.status === "error" && (
        <Notice
          tone="error"
          title={state.error.kind === "offline" ? "Backend offline" : "The report could not be loaded"}
          action={{ label: "Try again", onClick: onReload }}
        >
          {state.error.message}
        </Notice>
      )}
      {state.status === "ready" && <EvalsReport report={state.report} />}
    </main>
  );
}
