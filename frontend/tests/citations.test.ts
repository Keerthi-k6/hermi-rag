import { describe, expect, it } from "vitest";
import { splitCitations } from "../src/lib/citations";
import { formatDuration, formatScore, parseTags } from "../src/lib/format";

const text = (value: string) => ({ type: "text", text: value });
const citation = (marker: string) => ({ type: "citation", marker });

describe("splitCitations", () => {
  it("splits text around document and SQL markers", () => {
    expect(splitCitations("A [D1] b [S12].")).toEqual([text("A "), citation("D1"), text(" b "), citation("S12"), text(".")]);
  });

  it("handles adjacent and grouped markers", () => {
    expect(splitCitations("[D1][D2]")).toEqual([citation("D1"), citation("D2")]);
    expect(splitCitations("[D1, S1]")).toEqual([citation("D1"), citation("S1")]);
  });

  it("leaves other brackets alone", () => {
    for (const value of ["[X1]", "[D]", "[d1]", "D1", "arr[0]", "[D1", "<b>[1]</b>"]) {
      expect(splitCitations(value)).toEqual([text(value)]);
    }
    expect(splitCitations("")).toEqual([]);
  });
});

describe("formatting", () => {
  it("parses tags", () => {
    expect(parseTags(" storage, ,streaming,storage ")).toEqual(["storage", "streaming"]);
    expect(parseTags(Array.from({ length: 30 }, (_, i) => `t${i}`).join(","))).toHaveLength(20);
  });

  it("formats durations and scores", () => {
    expect([0.42, 41.6, 1530].map(formatDuration)).toEqual(["0.4 ms", "42 ms", "1.53 s"]);
    expect([0, 0.0321, -1.5, 0.00001].map(formatScore)).toEqual(["0.000", "0.032", "-1.500", "1.0e-5"]);
  });
});
