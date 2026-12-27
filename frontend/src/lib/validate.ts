// Turns untrusted JSON into the types the UI relies on. Missing optional fields get neutral defaults,
// malformed list items are dropped, and a payload without its essential field returns null.
import {
  RETRIEVAL_MODES,
  ROUTES,
  type Answer,
  type ChatEvent,
  type Citation,
  type Health,
  type RetrievedChunk,
  type Route,
  type SqlResult,
  type TraceStep,
} from "../types/api";
import type { SseMessage } from "./sse";

export type JsonObject = Record<string, unknown>;

export function isObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const text = (value: unknown, fallback = ""): string => (typeof value === "string" ? value : fallback);
const textOrNull = (value: unknown): string | null => (typeof value === "string" ? value : null);
const numberOrNull = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;
const number = (value: unknown, fallback = 0): number => numberOrNull(value) ?? fallback;
const strings = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

function list<T>(value: unknown, parse: (item: unknown, index: number) => T | null): T[] {
  if (!Array.isArray(value)) return [];
  return value.map(parse).filter((item): item is T => item !== null);
}

function parseRoute(value: unknown): Route | null {
  return ROUTES.find((route) => route === value) ?? null;
}

function parseChunk(value: unknown, index: number): RetrievedChunk | null {
  if (!isObject(value) || !isObject(value.chunk) || typeof value.chunk.id !== "string") return null;
  const { chunk } = value;
  const scores: Record<string, number> = {};
  if (isObject(value.scores)) {
    for (const [stage, score] of Object.entries(value.scores)) {
      const parsed = numberOrNull(score);
      if (parsed !== null) scores[stage] = parsed;
    }
  }
  return {
    chunk: {
      id: value.chunk.id,
      doc_id: text(chunk.doc_id),
      title: text(chunk.title, "Untitled document"),
      section: text(chunk.section),
      text: text(chunk.text),
      position: number(chunk.position),
      tags: strings(chunk.tags),
      source_path: text(chunk.source_path),
    },
    rank: number(value.rank, index + 1),
    score: number(value.score),
    scores,
  };
}

function parseSql(value: unknown): SqlResult | null {
  if (!isObject(value) || typeof value.sql !== "string") return null;
  const rows = list(value.rows, (row) => (Array.isArray(row) ? (row as unknown[]) : null));
  return {
    sql: value.sql,
    columns: strings(value.columns),
    rows,
    row_count: number(value.row_count, rows.length),
    truncated: value.truncated === true,
    elapsed_ms: number(value.elapsed_ms),
    error: textOrNull(value.error),
  };
}

function parseTraceStep(value: unknown): TraceStep | null {
  if (!isObject(value) || typeof value.name !== "string") return null;
  const status = value.status === "error" || value.status === "retry" ? value.status : "ok";
  return {
    name: value.name,
    status,
    duration_ms: number(value.duration_ms),
    attributes: isObject(value.attributes) ? value.attributes : {},
  };
}

function parseCitation(value: unknown): Citation | null {
  if (!isObject(value) || typeof value.marker !== "string") return null;
  return {
    marker: value.marker,
    kind: value.kind === "sql" ? "sql" : "document",
    title: text(value.title, "Untitled source"),
    snippet: text(value.snippet),
    chunk_id: textOrNull(value.chunk_id),
    doc_id: textOrNull(value.doc_id),
    section: textOrNull(value.section),
    score: numberOrNull(value.score),
  };
}

export function parseAnswer(value: unknown): Answer | null {
  if (!isObject(value) || typeof value.text !== "string") return null;
  const usage = isObject(value.usage) ? value.usage : {};
  const provider = text(value.llm_provider);
  return {
    text: value.text,
    route: parseRoute(value.route),
    refused: value.refused === true,
    refusal_reason: textOrNull(value.refusal_reason),
    citations: list(value.citations, parseCitation),
    chunks: list(value.chunks, parseChunk),
    sql: parseSql(value.sql),
    trace: list(value.trace, parseTraceStep),
    trace_id: text(value.trace_id),
    retries: number(value.retries),
    usage: {
      input_tokens: number(usage.input_tokens),
      output_tokens: number(usage.output_tokens),
      estimated: usage.estimated === true,
    },
    latency_ms: number(value.latency_ms),
    llm_provider: provider,
    llm_model: text(value.llm_model),
    is_mock: value.is_mock === true || provider === "mock",
  };
}

export function parseHealth(value: unknown): Health | null {
  if (!isObject(value) || typeof value.status !== "string") return null;
  const provider = text(value.llm_provider);
  const enabled = strings(isObject(value.components) ? value.components.modes : undefined);
  const modes = RETRIEVAL_MODES.filter((mode) => enabled.includes(mode));
  return {
    status: value.status,
    llm_provider: provider,
    is_mock: value.is_mock === true || provider === "mock",
    // A server that does not list its modes gets the full choice.
    modes: modes.length > 0 ? modes : [...RETRIEVAL_MODES],
  };
}

/** Returns null for unknown event names and for payloads that cannot be used. */
export function parseChatEvent(message: SseMessage): ChatEvent | null {
  if (message.event === "done") return { type: "done" };

  let data: unknown;
  try {
    data = JSON.parse(message.data);
  } catch {
    data = null;
  }
  // An error event must never be lost, even when its payload is unreadable.
  if (message.event === "error") {
    const reason = isObject(data) ? text(data.message) : "";
    return { type: "error", message: reason || "The server reported an error without details." };
  }
  if (!isObject(data)) return null;

  switch (message.event) {
    case "route":
      return { type: "route", route: parseRoute(data.route), reason: text(data.reason) };
    case "retrieval":
      return Array.isArray(data.chunks) ? { type: "retrieval", chunks: list(data.chunks, parseChunk) } : null;
    case "sql": {
      const result = parseSql(data);
      return result && { type: "sql", result };
    }
    case "trace": {
      const step = parseTraceStep(data);
      return step && { type: "trace", step };
    }
    case "token":
      return typeof data.text === "string" ? { type: "token", text: data.text } : null;
    case "final": {
      const answer = parseAnswer(data);
      return answer && { type: "final", answer };
    }
    default:
      return null;
  }
}
