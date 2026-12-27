import { describe, expect, it } from "vitest";
import { RETRIEVAL_MODES } from "../types/api";
import { parseHealth } from "./validate";

describe("parseHealth", () => {
  it("offers only the modes the server has enabled", () => {
    const health = parseHealth({ status: "ok", components: { modes: ["bm25", "hybrid", "unknown"] } });
    expect(health?.modes).toEqual(["bm25", "hybrid"]);
  });

  it("offers every mode when the server does not list any", () => {
    expect(parseHealth({ status: "ok" })?.modes).toEqual([...RETRIEVAL_MODES]);
  });
});
