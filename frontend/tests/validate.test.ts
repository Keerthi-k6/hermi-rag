import { describe, expect, it } from "vitest";
import { parseAnswer, parseChatEvent, parseHealth } from "../src/lib/validate";
import { rawAnswer, rawChunk, rawSql } from "./fixtures";

const event = (name: string, data: unknown) => parseChatEvent({ event: name, data: JSON.stringify(data) });

describe("parseChatEvent", () => {
  it("parses every event in the contract", () => {
    expect(event("route", { route: "docs", reason: "concept" })).toEqual({ type: "route", route: "docs", reason: "concept" });
    expect(event("retrieval", { chunks: [rawChunk] })).toEqual({ type: "retrieval", chunks: [rawChunk] });
    expect(event("sql", rawSql)).toEqual({ type: "sql", result: rawSql });
    expect(event("trace", rawAnswer.trace[0])).toEqual({ type: "trace", step: rawAnswer.trace[0] });
    expect(event("token", { text: "hi" })).toEqual({ type: "token", text: "hi" });
    expect(event("final", rawAnswer)).toEqual({ type: "final", answer: rawAnswer });
    expect(event("error", { message: "boom" })).toEqual({ type: "error", message: "boom" });
    expect(event("done", {})).toEqual({ type: "done" });
  });

  it.each(["route", "retrieval", "sql", "trace", "token", "final", "surprise"])(
    "ignores unusable %s payloads",
    (name) => {
      for (const data of ["{broken", "null", "[]", "3", '"text"']) {
        expect(parseChatEvent({ event: name, data })).toBeNull();
      }
    },
  );

  it("still reports an error whose payload is unreadable", () => {
    expect(parseChatEvent({ event: "error", data: "oops" })).toMatchObject({ type: "error" });
  });

  it("drops malformed chunks and scores but keeps the good ones", () => {
    const chunks = [null, { chunk: {} }, { chunk: { id: "x" }, scores: { bm25: "high", rrf: 0.5 } }];
    expect(event("retrieval", { chunks })).toMatchObject({
      chunks: [{ chunk: { id: "x", tags: [] }, rank: 3, score: 0, scores: { rrf: 0.5 } }],
    });
  });
});

describe("parseAnswer and parseHealth", () => {
  it("fills in defaults when only the text is present", () => {
    expect(parseAnswer({ text: "hi", citations: "no", sql: 4 })).toMatchObject({
      route: null,
      refused: false,
      citations: [],
      chunks: [],
      sql: null,
      is_mock: false,
    });
  });

  it("treats the mock provider as a mock even without the flag", () => {
    expect(parseAnswer({ text: "", llm_provider: "mock" })?.is_mock).toBe(true);
    expect(parseHealth({ status: "ok", llm_provider: "mock" })?.is_mock).toBe(true);
  });

  it("rejects a health response without a status", () => {
    expect(parseHealth({})).toBeNull();
  });
});
