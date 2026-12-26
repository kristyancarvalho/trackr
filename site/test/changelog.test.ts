import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { hasBinary, parseChangelog, segments } from "../src/lib/changelog";

const source = readFileSync(new URL("../../CHANGELOG.md", import.meta.url), "utf8");

describe("changelog", () => {
  const releases = parseChangelog(source);

  it("keeps every version of the file, newest first", () => {
    const headings = source.split("\n").filter((line) => line.startsWith("## "));
    expect(releases).toHaveLength(headings.length);
    expect(releases.at(-1)?.version).toBe("0.1.0");
    expect(releases.every((release) => release.items.length > 0)).toBe(true);
  });

  it("keeps every entry", () => {
    const entries = source.split("\n").filter((line) => line.startsWith("- "));
    expect(releases.flatMap((release) => release.items)).toHaveLength(entries.length);
  });

  it("separates code from text", () => {
    expect(segments("Add `trackr-bin`, the app.")).toEqual([
      { code: false, value: "Add " },
      { code: true, value: "trackr-bin" },
      { code: false, value: ", the app." },
    ]);
  });

  it("offers a binary only for the versions that attached one", () => {
    expect(hasBinary("0.1.3")).toBe(false);
    expect(hasBinary("0.3.0")).toBe(true);
  });
});
