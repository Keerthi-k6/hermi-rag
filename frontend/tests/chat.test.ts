import { describe, expect, it } from "vitest";
import { INCOMPLETE_MESSAGE, chatReducer, initialChatState, progressLabel } from "../src/state/chat";
import type { RetrievedChunk, SqlResult, TraceStep } from "../src/types/api";
import { applyEvents, askedState, makeAnswer, rawAnswer, rawChunk, rawSql, turnOf } from "./fixtures";

const chunks: RetrievedChunk[] = [rawChunk];
const sql: SqlResult = rawSql;
const step: TraceStep = { name: "retrieve", status: "retry", duration_ms: 2, attributes: {} };

describe("streaming events", () => {
  it("starts a streaming turn on ask", () => {
    expect(turnOf(askedState())).toMatchObject({ status: "streaming", text: "", answer: null, error: null });
  });

  it("stores route, retrieval, sql and trace", () => {
    const turn = turnOf(
      applyEvents(
        askedState(),
        { type: "route", route: "hybrid", reason: "needs both" },
        { type: "retrieval", chunks },
        { type: "trace", step },
        { type: "sql", result: sql },
        { type: "trace", step },
      ),
    );
    expect(turn).toMatchObject({ route: "hybrid", routeReason: "needs both", chunks, sql, trace: [step, step] });
  });

  it("appends tokens, then replaces them with the final text", () => {
    const streamed = applyEvents(askedState(), { type: "token", text: "Row " }, { type: "token", text: "groups" });
    expect(turnOf(streamed).text).toBe("Row groups");

    const final = applyEvents(streamed, { type: "final", answer: makeAnswer() }, { type: "token", text: "late" });
    expect(turnOf(final)).toMatchObject({ text: rawAnswer.text, status: "streaming" });
    expect(turnOf(applyEvents(final, { type: "done" })).status).toBe("complete");
  });

  it("keeps streamed evidence when the final answer leaves it out", () => {
    const turn = turnOf(
      applyEvents(
        askedState(),
        { type: "retrieval", chunks },
        { type: "sql", result: sql },
        { type: "trace", step },
        { type: "final", answer: makeAnswer({ chunks: [], sql: null, trace: [] }) },
      ),
    );
    expect(turn).toMatchObject({ chunks, sql, trace: [step] });
  });

  it("keeps the error message and partial text when done follows error", () => {
    const turn = turnOf(
      applyEvents(askedState(), { type: "token", text: "Par" }, { type: "error", message: "boom" }, { type: "done" }),
    );
    expect(turn).toMatchObject({ status: "error", error: "boom", text: "Par" });
  });

  it("treats done without a final answer as an error", () => {
    expect(turnOf(applyEvents(askedState(), { type: "done" }))).toMatchObject({ status: "error", error: INCOMPLETE_MESSAGE });
  });
});

describe("stream endings", () => {
  it("accepts a closed stream only after a final answer", () => {
    const closed = { type: "stream_closed", turnId: "t1" } as const;
    expect(turnOf(chatReducer(askedState(), closed)).status).toBe("error");
    const answered = applyEvents(askedState(), { type: "final", answer: makeAnswer() });
    expect(turnOf(chatReducer(answered, closed)).status).toBe("complete");
  });

  it("records a failed request", () => {
    const state = chatReducer(askedState(), { type: "failed", turnId: "t1", message: "offline" });
    expect(turnOf(state)).toMatchObject({ status: "error", error: "offline" });
  });

  it("keeps partial text after a stop and ignores later events", () => {
    const partial = applyEvents(askedState(), { type: "token", text: "Par" });
    const stopped = chatReducer(partial, { type: "stopped", turnId: "t1" });
    const after = applyEvents(stopped, { type: "token", text: "tial" }, { type: "error", message: "x" }, { type: "done" });
    expect(turnOf(after)).toMatchObject({ status: "stopped", text: "Par", error: null });
  });

  it("ignores events for an unknown turn", () => {
    const state = askedState();
    expect(chatReducer(state, { type: "event", turnId: "nope", event: { type: "token", text: "x" } })).toEqual(state);
  });
});

describe("conversations", () => {
  it("adds a new conversation first and keeps updating the old one", () => {
    const state = applyEvents(chatReducer(askedState(), { type: "new_conversation", id: "c2" }), { type: "token", text: "hi" });
    expect(state.activeId).toBe("c2");
    expect(state.conversations.map(({ id }) => id)).toEqual(["c2", "c1"]);
    expect(turnOf(state).text).toBe("hi");
  });

  it("reuses an empty conversation", () => {
    const state = chatReducer(initialChatState("c1"), { type: "new_conversation", id: "c2" });
    expect(state).toEqual(initialChatState("c1"));
  });

  it("selects only conversations that exist", () => {
    const state = chatReducer(askedState(), { type: "new_conversation", id: "c2" });
    expect(chatReducer(state, { type: "select_conversation", id: "c1" }).activeId).toBe("c1");
    expect(chatReducer(state, { type: "select_conversation", id: "zz" })).toBe(state);
  });
});

it("describes progress from what has arrived", () => {
  const routed = applyEvents(askedState(), { type: "route", route: "docs", reason: "" });
  const found = applyEvents(routed, { type: "retrieval", chunks });
  const writing = applyEvents(found, { type: "token", text: "A" });
  expect([askedState(), routed, found, writing].map((state) => progressLabel(turnOf(state)))).toEqual([
    "Choosing where to look",
    "Searching the documents",
    "Evidence found, preparing the answer",
    "Writing the answer",
  ]);
});
