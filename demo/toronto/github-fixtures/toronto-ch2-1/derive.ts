// Derives the waypoint-ingest fixture set from toronto-waypoint: issue #1 starts from the
// single-file app Copilot Code generated instead of the spreadsheet prototype. Re-run after
// refreshing toronto-waypoint:
//   bun scripts/demo/github-fixtures/waypoint-ingest/derive.ts
import { copyFileSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const here = import.meta.dir;
const source = join(here, "..", "toronto-waypoint");

const replacements: [string, string][] = [
	[
		"The prototype checks one supplier, read from a spreadsheet.",
		"Copilot Code generated Waypoint as a single HTML file.",
	],
	[
		"one supplier, from a spreadsheet export.",
		"a single HTML file with no server behind it.",
	],
	[
		"Start from the prototype in prototype/.",
		"Start from waypoint.html; the data is in data/oracle-erp-sandbox.json.",
	],
	[
		"Waypoint now reads every supplier and every invoice from Oracle ERP instead of the spreadsheet,",
		"Waypoint now runs as a local app on Oracle ERP data: every supplier and every invoice,",
	],
];

let ledger = readFileSync(join(source, "ledger.json"), "utf8");
for (const [from, to] of replacements) {
	if (!ledger.includes(from))
		throw new Error(
			`derive: source no longer contains ${JSON.stringify(from)}`,
		);
	ledger = ledger.split(from).join(to);
}
writeFileSync(join(here, "ledger.json"), ledger);
copyFileSync(join(source, "personas.json"), join(here, "personas.json"));
console.log("waypoint-ingest: derived ledger.json and personas.json");
