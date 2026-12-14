import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { anchorMatches, parseMarkdown, type MarkdownBlock } from "../../lib/markdown";

export { headingSlug, refAnchor } from "../../lib/markdown";

/**
 * Small, safe Markdown renderer for contract and source documents: headings, paragraphs
 * (single newlines become line breaks), bullet and numbered lists, blockquotes, rules,
 * fenced code, and inline bold, italic, code and http(s) links. It builds React nodes,
 * never HTML strings, so document text can't inject markup.
 */

const INLINE = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g;

function renderInline(text: string): ReactNode[] {
  return text.split(INLINE).map((part, index) => {
    if (!part) {
      return null;
    }
    if ((part.startsWith("**") && part.endsWith("**")) || (part.startsWith("__") && part.endsWith("__"))) {
      return (
        <strong key={index} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 1) {
      return (
        <code key={index} className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.85em]">
          {part.slice(1, -1)}
        </code>
      );
    }
    const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(part);
    if (link) {
      return /^https?:\/\//i.test(link[2]) ? (
        <a
          key={index}
          href={link[2]}
          target="_blank"
          rel="noreferrer"
          className="text-blue-700 hover:underline"
        >
          {link[1]}
        </a>
      ) : (
        <Fragment key={index}>{link[1]}</Fragment>
      );
    }
    if (
      part.length > 2 &&
      ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_")))
    ) {
      return <em key={index}>{part.slice(1, -1)}</em>;
    }
    return <Fragment key={index}>{part}</Fragment>;
  });
}

const HEADING_CLASS: Record<number, string> = {
  1: "text-lg font-semibold text-slate-950",
  2: "text-base font-semibold text-slate-950",
  3: "text-sm font-semibold text-slate-900",
};

export function MarkdownDocument({
  text,
  anchor,
  className,
}: {
  text: string;
  anchor?: string | null;
  className?: string;
}) {
  const blocks = parseMarkdown(text);
  const containerRef = useRef<HTMLDivElement>(null);
  const target = anchor
    ? (blocks.find(
        (block): block is Extract<MarkdownBlock, { kind: "heading" }> =>
          block.kind === "heading" && anchorMatches(block.slug, anchor),
      )?.slug ?? null)
    : null;
  const [highlighted, setHighlighted] = useState<string | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!target || !container) {
      return;
    }
    const heading = container.querySelector<HTMLElement>(`[data-anchor="${CSS.escape(target)}"]`);
    if (heading) {
      container.scrollTo({ top: Math.max(0, heading.offsetTop - 8) });
    }
    setHighlighted(target);
    const timer = window.setTimeout(() => setHighlighted(null), 2600);
    return () => window.clearTimeout(timer);
  }, [target, text]);

  const mark = (section: string | null) =>
    section && section === highlighted
      ? "rounded-sm bg-amber-100 ring-4 ring-amber-100 transition-colors duration-700"
      : "rounded-sm bg-transparent ring-0 ring-transparent transition-colors duration-700";

  return (
    <div
      ref={containerRef}
      className={`relative space-y-3 text-sm leading-6 text-slate-700 ${className ?? ""}`}
    >
      {blocks.map((block, index) => {
        switch (block.kind) {
          case "heading": {
            const Tag = `h${Math.min(block.level + 1, 6)}` as "h2";
            return (
              <Tag
                key={index}
                data-anchor={block.slug}
                className={`${HEADING_CLASS[block.level] ?? HEADING_CLASS[3]} ${
                  block.level > 1 ? "pt-2" : ""
                } ${mark(block.section)}`}
              >
                {renderInline(block.text)}
              </Tag>
            );
          }
          case "paragraph":
            return (
              <p key={index} className={mark(block.section)}>
                {block.lines.map((line, lineIndex) => (
                  <Fragment key={lineIndex}>
                    {lineIndex > 0 ? <br /> : null}
                    {renderInline(line)}
                  </Fragment>
                ))}
              </p>
            );
          case "list": {
            const List = block.ordered ? "ol" : "ul";
            return (
              <List
                key={index}
                className={`${block.ordered ? "list-decimal" : "list-disc"} space-y-1 pl-5 ${mark(
                  block.section,
                )}`}
              >
                {block.items.map((item, itemIndex) => (
                  <li key={itemIndex}>{renderInline(item)}</li>
                ))}
              </List>
            );
          }
          case "quote":
            return (
              <blockquote
                key={index}
                className={`border-l-2 border-slate-200 pl-3 text-slate-500 ${mark(block.section)}`}
              >
                {block.lines.map((line, lineIndex) => (
                  <Fragment key={lineIndex}>
                    {lineIndex > 0 ? <br /> : null}
                    {renderInline(line)}
                  </Fragment>
                ))}
              </blockquote>
            );
          case "code":
            return (
              <pre
                key={index}
                className="overflow-auto rounded-md bg-slate-50 px-3 py-2 font-mono text-xs text-slate-700"
              >
                {block.lines.join("\n")}
              </pre>
            );
          default:
            return <hr key={index} className="border-slate-200" />;
        }
      })}
    </div>
  );
}
