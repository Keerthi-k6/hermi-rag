// Mirrors src/data_rag_agent/models.py. Field names stay snake_case to match the JSON.

export const ROUTES = ["docs", "sql", "hybrid", "refuse"] as const;
export type Route = (typeof ROUTES)[number];

export const RETRIEVAL_MODES = ["bm25", "dense", "hybrid", "hybrid_rerank"] as const;
export type RetrievalMode = (typeof RETRIEVAL_MODES)[number];

export interface Chunk {
  id: string;
  doc_id: string;
  title: string;
  section: string;
  text: string;
  position: number;
  tags: string[];
  source_path: string;
}

export interface RetrievedChunk {
  chunk: Chunk;
  rank: number;
  score: number;
  scores: Record<string, number>;
}

export interface SqlResult {
  sql: string;
  columns: string[];
  rows: unknown[][];
  row_count: number;
  truncated: boolean;
  elapsed_ms: number;
  error: string | null;
}

export interface Citation {
  marker: string;
  kind: "document" | "sql";
  title: string;
  snippet: string;
  chunk_id: string | null;
  doc_id: string | null;
  section: string | null;
  score: number | null;
}

export interface TraceStep {
  name: string;
  status: "ok" | "error" | "retry";
  duration_ms: number;
  attributes: Record<string, unknown>;
}

export interface Usage {
  input_tokens: number;
  output_tokens: number;
  estimated: boolean;
}

export interface Answer {
  text: string;
  route: Route | null;
  refused: boolean;
  refusal_reason: string | null;
  citations: Citation[];
  chunks: RetrievedChunk[];
  sql: SqlResult | null;
  trace: TraceStep[];
  trace_id: string;
  retries: number;
  usage: Usage;
  latency_ms: number;
  llm_provider: string;
  llm_model: string;
  is_mock: boolean;
}

export interface ChatRequest {
  question: string;
  filters: { tags: string[]; doc_ids: string[] };
  mode: RetrievalMode;
}

export interface Health {
  status: string;
  llm_provider: string;
  is_mock: boolean;
  modes: RetrievalMode[];
}

export type ChatEvent =
  | { type: "route"; route: Route | null; reason: string }
  | { type: "retrieval"; chunks: RetrievedChunk[] }
  | { type: "sql"; result: SqlResult }
  | { type: "trace"; step: TraceStep }
  | { type: "token"; text: string }
  | { type: "final"; answer: Answer }
  | { type: "error"; message: string }
  | { type: "done" };
