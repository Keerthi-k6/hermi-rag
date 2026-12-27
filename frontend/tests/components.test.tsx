// These tests check rendered HTML only. They do not click, type, move focus or run effects.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Composer } from "../src/components/Composer";
import { EvalsView, type EvalsState } from "../src/components/EvalsPage";
import { EvidencePanel, type EvidenceTab } from "../src/components/EvidencePanel";
import { TurnView } from "../src/components/TurnView";
import { ApiError, OFFLINE_MESSAGE } from "../src/lib/api";
import { chatReducer, type Turn } from "../src/state/chat";
import type { Answer } from "../src/types/api";
import { applyEvents, askedState, makeAnswer, rawSql, turnOf } from "./fixtures";

const noop = () => undefined;
const answered = (overrides: Partial<Answer> = {}): Turn =>
  turnOf(applyEvents(askedState(), { type: "final", answer: makeAnswer(overrides) }, { type: "done" }));

const renderTurn = (turn: Turn) =>
  renderToStaticMarkup(
    <TurnView turn={turn} evidenceShown={false} onShowEvidence={noop} onOpenCitation={noop} onRetry={noop} />,
  );
const renderPanel = (turn: Turn | undefined, tab: EvidenceTab) =>
  renderToStaticMarkup(<EvidencePanel turn={turn} tab={tab} target={null} onTabChange={noop} onOpen={noop} />);
const renderEvals = (state: EvalsState) => renderToStaticMarkup(<EvalsView state={state} onReload={noop} />);

describe("TurnView", () => {
  it("renders citation markers as labelled buttons", () => {
    const html = renderTurn(answered());
    expect(html).toContain('aria-label="Open source D1: Parquet basics"');
    expect(html).toContain('class="marker marker--sql"');
    expect(html).not.toContain("Not answered");
  });

  it("leaves markers without a source as text", () => {
    const html = renderTurn(answered({ text: "Claim [D9].", citations: [] }));
    expect(html).toContain("[D9]");
    expect(html).not.toContain('class="marker');
  });

  it("escapes HTML in model text and in the question", () => {
    const html = renderTurn({ ...answered({ text: "<img src=x onerror=alert(1)>" }), question: "<script>" });
    expect(html).toContain("&lt;img src=x");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("<script>");
  });

  it("shows a refusal differently from an answer", () => {
    const html = renderTurn(answered({ text: "I cannot answer that.", refused: true, refusal_reason: "Out of scope", route: "refuse" }));
    expect(html).toContain("notice--refusal");
    expect(html).toContain("Not answered");
    expect(html).toContain("Reason: Out of scope");
  });

  it("labels mock answers, and only those", () => {
    expect(renderTurn(answered())).toContain("Answers do not reflect real model quality.");
    expect(renderTurn(answered({ is_mock: false }))).not.toContain("Mock LLM");
  });

  it("marks the live region busy while streaming", () => {
    const html = renderTurn(turnOf(askedState()));
    expect(html).toContain('aria-live="polite" aria-busy="true"');
    expect(html).toContain("Choosing where to look");
  });

  it("shows an error with the partial text", () => {
    const turn = turnOf(applyEvents(askedState(), { type: "token", text: "Partial" }, { type: "error", message: "Model timed out" }));
    const html = renderTurn(turn);
    expect(html).toContain('role="alert"');
    expect(html).toContain("Model timed out The text above is incomplete.");
    expect(html).toContain("Partial");
  });

  it("shows a stopped answer", () => {
    expect(renderTurn(turnOf(chatReducer(askedState(), { type: "stopped", turnId: "t1" })))).toContain("Stopped");
  });
});

describe("Composer", () => {
  const draft = { question: "Why?", mode: "hybrid", tags: "" } as const;
  const render = (streaming: boolean, question: string = draft.question) =>
    renderToStaticMarkup(
      <Composer draft={{ ...draft, question }} streaming={streaming} onChange={noop} onAsk={noop} onStop={noop} />,
    );

  it("offers every mode and swaps Ask for Stop", () => {
    for (const mode of ["bm25", "dense", "hybrid", "hybrid_rerank"]) expect(render(false)).toContain(`value="${mode}"`);
    expect(render(false)).toContain(">Ask<");
    expect(render(true)).toContain(">Stop<");
  });

  it("disables Ask for a blank question", () => {
    expect(render(false, "  ")).toContain('disabled=""');
  });
});

describe("EvidencePanel", () => {
  it("explains itself before the first question", () => {
    expect(renderPanel(undefined, "sources")).toContain("once you ask a question");
  });

  it("lists sources with section, snippet and score", () => {
    const html = renderPanel(answered(), "sources");
    for (const text of ['id="source-D1"', "Section: Row groups", "Row groups hold", "Score 0.032", "See the query and result"]) {
      expect(html).toContain(text);
    }
  });

  it("shows rank and only the stages that ran", () => {
    const html = renderPanel(answered(), "passages");
    for (const text of ["BM25", "7.250", "Fused (RRF)", 'aria-label="Rank 1"']) expect(html).toContain(text);
    expect(html).not.toContain("Rerank");
  });

  it("shows SQL text, rows, nulls and the truncated notice", () => {
    const html = renderPanel(answered({ sql: { ...rawSql, truncated: true } }), "sql");
    for (const text of ["SELECT region, total FROM sales", "North", "null", "Result truncated"]) expect(html).toContain(text);
  });

  it("shows a SQL error instead of a result", () => {
    const html = renderPanel(answered({ sql: { ...rawSql, rows: [], error: "Table not allowed" } }), "sql");
    expect(html).toContain("Table not allowed");
    expect(html).not.toContain("returned no rows");
  });

  it("shows trace steps and run details", () => {
    const html = renderPanel(answered(), "trace");
    for (const text of ["1.5 ms", "<dt>Route</dt><dd>hybrid</dd>", "1.53 s", "Tokens (estimated)", "1,200 in, 34 out"]) {
      expect(html).toContain(text);
    }
    const exact = answered({ usage: { input_tokens: 1, output_tokens: 1, estimated: false } });
    expect(renderPanel(exact, "trace")).not.toContain("estimated");
  });
});

describe("EvalsView", () => {
  it("shows loading, missing and offline states", () => {
    expect(renderEvals({ status: "loading" })).toContain("Loading the report");
    expect(renderEvals({ status: "missing" })).toContain("No report yet");
    const offline = renderEvals({ status: "error", error: new ApiError("offline", OFFLINE_MESSAGE) });
    expect(offline).toContain("Backend offline");
    expect(offline).toContain('role="alert"');
  });

  it("renders measured values and gives reasons for gaps", () => {
    const html = renderEvals({
      status: "ready",
      report: {
        generated_at: "2000-01-01",
        llm: { provider: "mock", model: "mock", is_mock: true },
        splits: { dev: { n: 4 }, heldout: { n: 2 } },
        retrieval: { bm25: { dev: { recall_at_5: 0.25, mrr_at_5: 0.125, n: 4 } } },
        end_to_end: { dev: { refusal_accuracy: { value: 0.5, n: 4 }, latency_p95: { value: null, reason: "No timer" } } },
        not_measured: [{ metric: "dense", reason: "No embedding model" }],
        extra: { note: "kept" },
      },
    });
    for (const text of ["Mock LLM", "0.250", "n = 4", "Held-out Recall@5", "No embedding model", "Refusal accuracy", "No timer", "kept"]) {
      expect(html).toContain(text);
    }
  });

  it("does not crash or invent numbers for an empty or malformed report", () => {
    const reports = [
      {},
      { llm: null, splits: [], retrieval: "x", end_to_end: 3, not_measured: {} },
      { splits: { dev: 5 }, retrieval: { bm25: null, dense: { dev: [] } }, end_to_end: { dev: null }, not_measured: [null, 1, {}] },
    ];
    for (const report of reports) expect(renderEvals({ status: "ready", report })).toContain("not measured");
  });
});
