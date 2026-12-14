import assert from "node:assert/strict";
import { test } from "node:test";
import { anchorMatches, headingSlug, parseMarkdown, refAnchor } from "./markdown.ts";

test("heading slugs match the citation anchors agents emit", () => {
  assert.equal(headingSlug("2. Unit price change"), "2-unit-price-change");
  assert.equal(headingSlug("5.4 Overbilling and disputed amounts"), "5-4-overbilling-and-disputed-amounts");
  assert.equal(headingSlug("3. Schedule A **pricing**"), "3-schedule-a-pricing");
  assert.equal(refAnchor("annterra-msa-amendment-2.md#2-unit-price-change"), "2-unit-price-change");
  assert.equal(refAnchor("annterra-msa.md"), null);
  assert.ok(anchorMatches("2-unit-price-change", "2-Unit-Price-Change"));
});

test("parses contract markdown into sectioned blocks", () => {
  const blocks = parseMarkdown(
    "# MSA Amendment 2\r\n\r\n**Supplier ID:** sup-016\r\n**Status:** In force\r\n\r\n" +
      "## 2. Unit price change\r\n\r\nUSD 3.40 per bottle.\r\n\r\n- Caldova\r\n- Annterra\r\n\r\n> Provenance: adapted.\r\n",
  );
  assert.deepEqual(
    blocks.map((block) => [block.kind, block.section]),
    [
      ["heading", null],
      ["paragraph", null],
      ["heading", "2-unit-price-change"],
      ["paragraph", "2-unit-price-change"],
      ["list", "2-unit-price-change"],
      ["quote", "2-unit-price-change"],
    ],
  );
  assert.deepEqual(blocks[1], {
    kind: "paragraph",
    lines: ["**Supplier ID:** sup-016", "**Status:** In force"],
    section: null,
  });
});
