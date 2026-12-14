/**
 * Block parser for the small Markdown subset used by contract and source documents.
 * Kept free of React so it can be unit-tested with `node --test`.
 */

export type MarkdownBlock =
  | { kind: "heading"; level: number; text: string; slug: string; section: string | null }
  | { kind: "paragraph"; lines: string[]; section: string | null }
  | { kind: "list"; ordered: boolean; items: string[]; section: string | null }
  | { kind: "quote"; lines: string[]; section: string | null }
  | { kind: "code"; lines: string[]; section: string | null }
  | { kind: "rule"; section: string | null };

/** GitHub-style heading anchor: "5.4 Overbilling" -> "5-4-overbilling". */
export function headingSlug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[*_`]/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}

/** The `#anchor` part of a citation ref, or null. */
export function refAnchor(ref: string | null | undefined): string | null {
  const anchor = ref?.split("#")[1]?.trim();
  return anchor ? anchor : null;
}

const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;

export function parseMarkdown(text: string): MarkdownBlock[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let section: string | null = null;
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    if (line.trimStart().startsWith("```")) {
      const code: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index].trimStart().startsWith("```")) {
        code.push(lines[index]);
        index += 1;
      }
      index += 1;
      blocks.push({ kind: "code", lines: code, section });
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) {
      const level = heading[1].length;
      const slug = headingSlug(heading[2]);
      // Level-1 titles don't open a section; level 2+ headings do.
      section = level > 1 ? slug : null;
      blocks.push({ kind: "heading", level, text: heading[2], slug, section });
      index += 1;
      continue;
    }
    if (RULE.test(line)) {
      blocks.push({ kind: "rule", section });
      index += 1;
      continue;
    }
    if (line.trimStart().startsWith(">")) {
      const quote: string[] = [];
      while (index < lines.length && lines[index].trimStart().startsWith(">")) {
        quote.push(lines[index].trimStart().replace(/^>\s?/, ""));
        index += 1;
      }
      blocks.push({ kind: "quote", lines: quote, section });
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = bullet ? null : NUMBERED.exec(line);
    if (bullet || numbered) {
      const ordered = Boolean(numbered);
      const pattern = ordered ? NUMBERED : BULLET;
      const items: string[] = [];
      while (index < lines.length) {
        const match = pattern.exec(lines[index]);
        if (!match) {
          break;
        }
        items.push(match[1]);
        index += 1;
      }
      blocks.push({ kind: "list", ordered, items, section });
      continue;
    }
    const paragraph: string[] = [];
    while (
      index < lines.length &&
      lines[index].trim() &&
      !HEADING.test(lines[index]) &&
      !BULLET.test(lines[index]) &&
      !NUMBERED.test(lines[index]) &&
      !lines[index].trimStart().startsWith(">") &&
      !lines[index].trimStart().startsWith("```")
    ) {
      paragraph.push(lines[index].trim());
      index += 1;
    }
    blocks.push({ kind: "paragraph", lines: paragraph, section });
  }
  return blocks;
}

/** Matches a citation anchor to a heading slug, tolerating minor punctuation differences. */
export function anchorMatches(slug: string, anchor: string): boolean {
  const squash = (value: string) => value.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  return slug === anchor.toLowerCase() || squash(slug) === squash(anchor);
}
