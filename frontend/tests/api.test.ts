import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchEvals, fetchHealth, isAbort, streamChat } from "../src/lib/api";
import type { ChatEvent, ChatRequest } from "../src/types/api";

const body: ChatRequest = { question: "q", mode: "bm25", filters: { tags: ["storage"], doc_ids: [] } };
const encoder = new TextEncoder();
const signal = () => new AbortController().signal;

function stubFetch(respond: (init: RequestInit) => Response | Promise<Response>) {
  const mock = vi.fn((_path: string, init: RequestInit) => Promise.resolve(respond(init)));
  vi.stubGlobal("fetch", mock);
  return mock;
}

function sse(start: (controller: ReadableStreamDefaultController<Uint8Array>) => void): Response {
  return new Response(new ReadableStream({ start }), {
    headers: { "Content-Type": "text/event-stream; charset=utf-8" },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("streamChat", () => {
  it("posts the request and delivers events until done", async () => {
    const mock = stubFetch(() =>
      sse((controller) => {
        controller.enqueue(encoder.encode('event: token\ndata: {"te'));
        controller.enqueue(encoder.encode('xt":"hi"}\n\nevent: token\ndata: {bad\n\nevent: done\ndata: {}\n\n'));
        controller.enqueue(encoder.encode('event: token\ndata: {"text":"after done"}\n\n'));
      }),
    );
    const events: ChatEvent[] = [];
    await streamChat(body, signal(), (event) => events.push(event));

    expect(events).toEqual([{ type: "token", text: "hi" }, { type: "done" }]);
    const [path, init] = mock.mock.calls[0] ?? [];
    expect(path).toBe("/api/chat/stream");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual(body);
  });

  it("rejects with an AbortError when stopped mid-stream", async () => {
    const controller = new AbortController();
    stubFetch(({ signal: requestSignal }) =>
      sse((stream) => {
        stream.enqueue(encoder.encode('event: token\ndata: {"text":"hi"}\n\n'));
        requestSignal?.addEventListener("abort", () => stream.error(new DOMException("Aborted", "AbortError")));
      }),
    );
    const events: ChatEvent[] = [];
    const error: unknown = await streamChat(body, controller.signal, (event) => {
      events.push(event);
      controller.abort();
    }).catch((reason: unknown) => reason);
    expect(isAbort(error)).toBe(true);
    expect(events).toHaveLength(1);
  });

  it("reports a dropped connection", async () => {
    stubFetch(() => sse((stream) => stream.error(new TypeError("network error"))));
    await expect(streamChat(body, signal(), () => undefined)).rejects.toMatchObject({ kind: "offline" });
  });

  it("rejects a response that is not an event stream", async () => {
    stubFetch(() => new Response("<html>", { headers: { "Content-Type": "text/html" } }));
    await expect(streamChat(body, signal(), () => undefined)).rejects.toMatchObject({ kind: "protocol" });
  });

  it("shows the field errors of a 422", async () => {
    stubFetch(() => Response.json({ detail: [{ msg: "Too long" }, { msg: "Bad mode" }] }, { status: 422 }));
    await expect(streamChat(body, signal(), () => undefined)).rejects.toMatchObject({
      kind: "http",
      status: 422,
      message: "Too long; Bad mode",
    });
  });
});

describe("offline detection", () => {
  it("recognises a refused connection, a gateway error and the empty 500 from the dev proxy", async () => {
    const failures = [
      () => Promise.reject(new TypeError("Failed to fetch")),
      () => new Response("Bad gateway", { status: 502 }),
      () => new Response("", { status: 500 }),
    ];
    for (const fail of failures) {
      stubFetch(fail);
      await expect(fetchHealth(signal())).rejects.toMatchObject({ kind: "offline" });
    }
  });

  it("does not call a server error offline", async () => {
    stubFetch(() => new Response("Internal Server Error", { status: 500 }));
    await expect(fetchHealth(signal())).rejects.toMatchObject({ kind: "http", status: 500 });
  });
});

describe("fetchEvals", () => {
  it("returns the report, or null on 404", async () => {
    stubFetch(() => Response.json({ generated_at: "now" }));
    await expect(fetchEvals(signal())).resolves.toEqual({ generated_at: "now" });
    stubFetch(() => Response.json({ detail: "No report" }, { status: 404 }));
    await expect(fetchEvals(signal())).resolves.toBeNull();
  });

  it("rejects a report that is not an object", async () => {
    stubFetch(() => Response.json([]));
    await expect(fetchEvals(signal())).rejects.toMatchObject({ kind: "protocol" });
  });
});
