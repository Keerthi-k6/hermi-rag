import type { ChatEvent, ChatRequest, Health } from "../types/api";
import { SseParser } from "./sse";
import { isObject, parseChatEvent, parseHealth, type JsonObject } from "./validate";

export type ApiErrorKind = "offline" | "http" | "protocol";

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    message: string,
    readonly status: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const OFFLINE_MESSAGE = "The API is not reachable. Start the backend, then try again.";
const GATEWAY_STATUSES = [502, 503, 504];

export function isAbort(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  return new ApiError("protocol", error instanceof Error ? error.message : "Unexpected error.");
}

/** FastAPI sends `detail` as a string, or as a list of field errors for a 422. */
function errorDetail(status: number, text: string): string {
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    body = null;
  }
  const detail = isObject(body) ? body.detail : null;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) => (isObject(item) && typeof item.msg === "string" ? [item.msg] : []));
    if (messages.length > 0) return messages.join("; ");
  }
  return `The API answered with status ${status}.`;
}

async function request(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ApiError("offline", OFFLINE_MESSAGE);
  }
  if (response.ok) return response;

  const { status } = response;
  const text = await response.text();
  // The Vite dev proxy answers an empty 500 when the backend is down.
  if (GATEWAY_STATUSES.includes(status) || (status === 500 && text === "")) {
    throw new ApiError("offline", OFFLINE_MESSAGE, status);
  }
  throw new ApiError("http", errorDetail(status, text), status);
}

async function getJson(path: string, signal: AbortSignal): Promise<unknown> {
  const response = await request(path, { signal, headers: { Accept: "application/json" } });
  try {
    return await response.json();
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ApiError("protocol", `${path} did not return valid JSON.`);
  }
}

export async function fetchHealth(signal: AbortSignal): Promise<Health> {
  const health = parseHealth(await getJson("/api/health", signal));
  if (!health) throw new ApiError("protocol", "The health check returned an unexpected response.");
  return health;
}

/** Resolves to null when the backend has no report yet. */
export async function fetchEvals(signal: AbortSignal): Promise<JsonObject | null> {
  try {
    const report = await getJson("/api/evals", signal);
    if (!isObject(report)) throw new ApiError("protocol", "The evaluation report is not a JSON object.");
    return report;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/**
 * Streams one answer. Resolves when a `done` event arrives or the body ends; the caller decides whether
 * the events received add up to a complete answer. Rejects with an AbortError when `signal` fires.
 */
export async function streamChat(
  body: ChatRequest,
  signal: AbortSignal,
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await request("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.body || !response.headers.get("content-type")?.includes("text/event-stream")) {
    throw new ApiError("protocol", "The API did not return an event stream.");
  }

  const reader = response.body.getReader();
  const parser = new SseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      signal.throwIfAborted();
      if (done) return;
      for (const message of parser.push(value)) {
        const event = parseChatEvent(message);
        if (event) onEvent(event);
        if (event?.type === "done") return;
      }
    }
  } catch (error) {
    if (signal.aborted || isAbort(error)) throw new DOMException("Stopped", "AbortError");
    throw new ApiError("offline", "The connection dropped before the answer was complete.");
  } finally {
    reader.cancel().catch(() => undefined);
  }
}
