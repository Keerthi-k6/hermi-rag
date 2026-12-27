import { describe, expect, it } from "vitest";
import { SseParser, type SseMessage } from "../src/lib/sse";

const encoder = new TextEncoder();

function parse(...chunks: (string | Uint8Array)[]): SseMessage[] {
  const parser = new SseParser();
  return chunks.flatMap((chunk) => parser.push(typeof chunk === "string" ? encoder.encode(chunk) : chunk));
}

describe("SseParser", () => {
  it("parses several events from one chunk", () => {
    expect(parse('event: token\ndata: {"text":"a"}\n\nevent: done\ndata: {}\n\n')).toEqual([
      { event: "token", data: '{"text":"a"}' },
      { event: "done", data: "{}" },
    ]);
  });

  it("gives the same result however the bytes are split", () => {
    const text = 'event: token\r\ndata: {"text":"naïve 数据 🚀"}\r\n\r\n: ping\r\nevent: token\r\ndata: one\r\ndata: two\r\n\r\n';
    const bytes = encoder.encode(text);
    const expected = [
      { event: "token", data: '{"text":"naïve 数据 🚀"}' },
      { event: "token", data: "one\ntwo" },
    ];
    for (let size = 1; size <= bytes.length; size += 1) {
      const chunks: Uint8Array[] = [];
      for (let at = 0; at < bytes.length; at += size) chunks.push(bytes.slice(at, at + size));
      expect(parse(...chunks), `chunk size ${size}`).toEqual(expected);
    }
  });

  it("does not read a CRLF split across chunks as a blank line", () => {
    expect(parse("event: token\r", "\ndata: x\r", "\n\r", "\n")).toEqual([{ event: "token", data: "x" }]);
  });

  it("survives an empty chunk between CR and LF", () => {
    expect(parse("data: a\r", "", "\ndata: b\r\n\r\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("accepts bare CR line endings", () => {
    expect(parse("event: a\rdata: 1\r\r")).toEqual([{ event: "a", data: "1" }]);
  });

  it("joins multi-line data with newlines and keeps empty data lines", () => {
    expect(parse("data: a\ndata:\ndata: b\n\n")).toEqual([{ event: "message", data: "a\n\nb" }]);
  });

  it("removes only one leading space and keeps later colons", () => {
    expect(parse("data:  a: b\n\ndata:c\n\n").map(({ data }) => data)).toEqual([" a: b", "c"]);
  });

  it("ignores comments, unknown fields and a leading byte order mark", () => {
    expect(parse("\uFEFF: hello\nid: 7\nretry: 10\nfoo\ndata: x\n\n")).toEqual([{ event: "message", data: "x" }]);
  });

  it("does not dispatch an event without data, nor leak its name into the next one", () => {
    expect(parse("event: ghost\n\ndata: x\n\n")).toEqual([{ event: "message", data: "x" }]);
  });

  it("discards an event that is not closed by a blank line", () => {
    expect(parse("data: whole\n\nevent: token\ndata: cut")).toEqual([{ event: "message", data: "whole" }]);
  });
});
