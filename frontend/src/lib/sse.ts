export interface SseMessage {
  event: string;
  data: string;
}

/**
 * Incremental server-sent events parser. Bytes may be split anywhere, including inside a multi-byte
 * character or between the CR and LF of one line ending.
 *
 * As in the SSE specification, an event that is not closed by a blank line is discarded.
 */
export class SseParser {
  private readonly decoder = new TextDecoder("utf-8");
  private pending = "";
  private skipLineFeed = false;
  private event = "";
  private data: string[] = [];

  push(bytes: Uint8Array): SseMessage[] {
    let text = this.decoder.decode(bytes, { stream: true });
    if (text === "") return [];
    if (this.skipLineFeed && text.startsWith("\n")) text = text.slice(1);
    this.skipLineFeed = false;

    const messages: SseMessage[] = [];
    let start = 0;
    for (const match of text.matchAll(/\r\n|\n|\r/g)) {
      const message = this.line(this.pending + text.slice(start, match.index));
      this.pending = "";
      if (message) messages.push(message);
      start = match.index + match[0].length;
    }
    this.pending += text.slice(start);
    this.skipLineFeed = text.endsWith("\r");
    return messages;
  }

  private line(line: string): SseMessage | null {
    if (line === "") return this.dispatch();

    const colon = line.indexOf(":");
    if (colon === 0) return null; // Comment, often used as a keep-alive.
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);

    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    return null;
  }

  private dispatch(): SseMessage | null {
    const message =
      this.data.length > 0 ? { event: this.event || "message", data: this.data.join("\n") } : null;
    this.event = "";
    this.data = [];
    return message;
  }
}
