import type { RetrievalMode, Route } from "../types/api";

export const MODE_LABELS: Record<RetrievalMode, string> = {
  bm25: "Keyword (BM25)",
  dense: "Dense vectors",
  hybrid: "Hybrid",
  hybrid_rerank: "Hybrid + rerank",
};

export const ROUTE_LABELS: Record<Route, string> = {
  docs: "Documents",
  sql: "SQL data",
  hybrid: "Documents and SQL data",
  refuse: "Refused",
};

export function formatDuration(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
  return `${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms`;
}

export function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

export function formatScore(value: number): string {
  if (value !== 0 && Math.abs(value) < 0.001) return value.toExponential(1);
  return value.toFixed(3);
}

/** Shows any JSON value as text. */
export function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (typeof value === "string") return value;
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function humanize(key: string): string {
  const words = key.replaceAll("_", " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Parses a comma-separated tag list, dropping blanks and repeats. The API accepts at most 20. */
export function parseTags(input: string): string[] {
  return [...new Set(input.split(",").map((tag) => tag.trim()).filter(Boolean))].slice(0, 20);
}
