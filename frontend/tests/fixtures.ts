import { parseAnswer } from "../src/lib/validate";
import { chatReducer, initialChatState, type ChatState, type Turn } from "../src/state/chat";
import type { Answer, ChatEvent } from "../src/types/api";

export const rawChunk = {
  chunk: {
    id: "parquet#1",
    doc_id: "parquet",
    title: "Parquet basics",
    section: "Row groups",
    text: "Row groups hold column chunks.",
    position: 1,
    tags: ["storage"],
    source_path: "docs/parquet.md",
  },
  rank: 1,
  score: 0.032,
  scores: { bm25: 7.25, rrf: 0.032 },
};

export const rawSql = {
  sql: "SELECT region, total FROM sales",
  columns: ["region", "total"],
  rows: [["North", 12], ["South", null]],
  row_count: 2,
  truncated: false,
  elapsed_ms: 3.2,
  error: null,
};

export const rawAnswer = {
  text: "Row groups hold column chunks [D1]. North sold 12 [S1].",
  route: "hybrid",
  refused: false,
  refusal_reason: null,
  citations: [
    { marker: "D1", kind: "document", title: "Parquet basics", snippet: "Row groups hold", chunk_id: "parquet#1", doc_id: "parquet", section: "Row groups", score: 0.032 },
    { marker: "S1", kind: "sql", title: "Sales by region", snippet: "2 rows", chunk_id: null, doc_id: null, section: null, score: null },
  ],
  chunks: [rawChunk],
  sql: rawSql,
  trace: [{ name: "route", status: "ok", duration_ms: 1.5, attributes: { route: "hybrid" } }],
  trace_id: "trace-1",
  retries: 1,
  usage: { input_tokens: 1200, output_tokens: 34, estimated: true },
  latency_ms: 1530,
  llm_provider: "mock",
  llm_model: "mock",
  is_mock: true,
};

export function makeAnswer(overrides: Partial<Answer> = {}): Answer {
  const answer = parseAnswer(rawAnswer);
  if (!answer) throw new Error("The answer fixture is invalid");
  return { ...answer, ...overrides };
}

export function askedState(): ChatState {
  return chatReducer(initialChatState("c1"), {
    type: "ask",
    conversationId: "c1",
    turnId: "t1",
    question: "What is a row group?",
    mode: "hybrid",
    tags: [],
  });
}

export function applyEvents(state: ChatState, ...events: ChatEvent[]): ChatState {
  return events.reduce((next, event) => chatReducer(next, { type: "event", turnId: "t1", event }), state);
}

export function turnOf(state: ChatState): Turn {
  const turn = state.conversations.flatMap(({ turns }) => turns).find(({ id }) => id === "t1");
  if (!turn) throw new Error("Turn t1 is missing");
  return turn;
}
