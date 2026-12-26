export interface Release {
  version: string;
  date: string;
  items: string[];
}

export interface Segment {
  code: boolean;
  value: string;
}

const heading = /^## (\d+\.\d+\.\d+) - (\d{4}-\d{2}-\d{2})\s*$/;

export function parseChangelog(source: string): Release[] {
  const releases: Release[] = [];
  for (const line of source.split("\n")) {
    const match = heading.exec(line);
    if (match?.[1] && match[2]) {
      releases.push({ version: match[1], date: match[2], items: [] });
    } else if (line.startsWith("- ")) {
      releases.at(-1)?.items.push(line.slice(2).trim());
    }
  }
  return releases;
}

export function segments(text: string): Segment[] {
  return text
    .split("`")
    .map((value, index) => ({ code: index % 2 === 1, value }))
    .filter((segment) => segment.value !== "");
}

export function hasBinary(version: string): boolean {
  const [major = 0, minor = 0] = version.split(".").map(Number);
  return major > 0 || minor >= 2;
}
