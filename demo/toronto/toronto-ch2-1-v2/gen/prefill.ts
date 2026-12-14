// Generates ../prefill.json. Run from the pack folder: bun gen\prefill.ts
// "Efe's rate check" is the fresh Project Jess types into (beats 1-2).
// "Waypoint" is "one we finished earlier" (beats 3-6): six sessions done, PR #7 merged, a daily automation.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (rel: string) => fileURLToPath(new URL(rel, import.meta.url));
const out = process.argv[2] ?? here("../prefill.json");
const old = JSON.parse(readFileSync(here("../prefill.json"), "utf8"));

const UPGRADE_TEXT =
	"Plan how to take Efe's app to production: our database, our sign-in, the same API our agents use, and our design system. File the issues and start a session for each.";

type Done = {
	key: string;
	issue: number;
	title: string;
	minutes: number;
	read: string;
	readResult: string;
	say: string;
	commit: string;
	file: string;
	fileText: string;
	handoff: string;
	pr?: number;
};

const done: Done[] = [
	{
		key: "invoices",
		issue: 9,
		title: "Move invoices to the system of record",
		minutes: 18,
		read: "src/data/invoices-excel.ts",
		readResult: "// Reads the 'Invoices' sheet of the Finance export in OneDrive through the Excel connector.\nexport async function loadInvoices(): Promise<Invoice[]> {",
		say: "Efe reads the Finance workbook from OneDrive. Moving invoices to Postgres behind the Waypoint API.",
		commit: "feat(api): read invoices from Postgres through the Waypoint API",
		file: "apps/api/invoices.mjs",
		fileText: "// Invoices come from Postgres through the Waypoint API, not the Finance workbook.\nexport const invoices = (db, supplierId) => db.query(\"select * from invoices where supplier_id = $1\", [supplierId]);\n",
		handoff: "Invoices come from Postgres through the Waypoint API (#9).",
	},
	{
		key: "ratecheck",
		issue: 10,
		title: "Port the rate check to the API, with tests",
		minutes: 22,
		read: "src/domain/rate-check.ts",
		readResult: "export function rateCheck(contract: Contract, invoices: Invoice[]): RateCheck {\n  const rate = contract.rateOn(invoice.date);",
		say: "Porting Efe's rate check to the API, with his Annterra cases as the tests.",
		commit: "feat(api): rate check as an API service with tests on Efe's cases",
		file: "apps/api/rate-check.test.mjs",
		fileText: "// Efe's cases: $3.40 contracted from 1 Oct 2026, $3.85 billed; 2610/2611/2612 overbilled $18,000/$18,900/$17,100.\n",
		handoff: "The rate check runs in the API; its tests are Efe's cases and pass (#10).",
	},
	{
		key: "contracts",
		issue: 11,
		title: "Contracts as records",
		minutes: 15,
		read: "src/data/contracts.ts",
		readResult: "export const contracts = [\n  { supplier: 'Annterra Pharma', product: 'TRX-20-30', rate: 3.40, from: '2026-10-01' },",
		say: "Efe's contracts are hard-coded. Making them records with their documents.",
		commit: "feat(api): contracts as records with their documents",
		file: "apps/api/contracts.mjs",
		fileText: "// Contracts are records with their documents (MSA, Amendment 2) and rate history.\n",
		handoff: "Contracts are records with their documents, including Amendment 2 (#11).",
	},
	{
		key: "signin",
		issue: 12,
		title: "Caldova sign-in",
		minutes: 12,
		read: "package.json",
		readResult: "\"name\": \"supplier-rate-check\",\n\"scripts\": { \"dev\": \"vite\" }",
		say: "Adding Entra sign-in in front of every route, with scoped API access.",
		commit: "feat(auth): Caldova sign-in with scoped API access",
		file: "apps/api/auth.mjs",
		fileText: "// Every route needs a signed-in caldova.com user.\n",
		handoff: "Every route sits behind Caldova sign-in (#12).",
	},
	{
		key: "case",
		issue: 13,
		title: "\"Share with Finance\" becomes a case",
		minutes: 16,
		read: "src/services/finance-draft.ts",
		readResult: "// Opens an Outlook draft to Finance with the overbilled invoices.\nexport function draftFinanceEmail(check: RateCheck) {",
		say: "Turning Efe's Outlook draft into a case: a recommendation and a draft a person approves.",
		commit: "feat(cases): Share with Finance opens a case",
		file: "apps/api/cases.mjs",
		fileText: "// A case carries the recommendation, the evidence and a draft for a person to approve.\n",
		handoff: "\"Share with Finance\" opens a case with a draft for a person to approve (#13).",
	},
	{
		key: "screen",
		issue: 14,
		title: "Rebuild the screen in our design style",
		minutes: 24,
		read: "src/App.tsx",
		readResult: "export default function App() {\n  return <RateCheckPage supplier=\"Annterra Pharma\" />;",
		say: "Rebuilding Efe's page in the Caldova design system: queue, invoice detail, rate-check panel.",
		commit: "feat(web): rebuild the rate-check screen in the Caldova design system",
		file: "apps/web/README.md",
		fileText: "Queue, invoice detail and rate-check panel, built with design-system/.\n",
		handoff: "The screens use the Caldova design system; PR #7 is merged (#14).",
		pr: 7,
	},
];

const child = (d: Done) => ({
	key: d.key,
	title: d.title,
	branch: `copilot-demo/issue-${d.issue}`,
	// No issue link: the app keys sessions by issue, and beat 2's live plan opens #9-#14 again.
	...(d.pr ? { pr: d.pr } : {}),
	minutes: d.minutes,
	prompt: `${d.title} (caldova/waypoint#${d.issue}). Start from Efe's code in prototype/supplier-rate-check and follow AGENTS.md.`,
	steps: [
		{
			say: d.say,
			tool: "powershell",
			title: `Read ${d.read}`,
			args: {
				command: `Get-Content prototype\\supplier-rate-check\\${d.read.replaceAll("/", "\\")} | Select-Object -First 12`,
				description: `Read ${d.read}`,
			},
			result: d.readResult,
		},
	],
	commit: { message: d.commit, files: { [d.file]: d.fileText } },
	handoff: d.handoff,
	summary: d.handoff,
	coordinatorReply: d.handoff,
});

const filler = old.projects.filter((p: { title: string }) =>
	["Finance ops weekly", "Month-end export reliability", "Design system adoption"].includes(p.title),
);

const prefill = {
	githubRepo: "caldova/waypoint",
	model: "claude-sonnet-5",
	projects: [
		{
			title: "Efe's rate check",
			turns: [],
			memory: [
				"Efe Abugo (efe@caldova.com) built the supplier rate check; finance ops is the customer.",
				"caldova/waypoint follows AGENTS.md and design-system/.",
			],
		},
		{
			title: "Waypoint",
			repo: true,
			memory: [
				"Waypoint is Efe's rate check built the production way: Postgres, Caldova sign-in, the Waypoint API, the design system.",
				"Efe's numbers are the reference: Annterra Pharma, $3.40 contracted from 1 Oct 2026, $3.85 billed, $54,000 overbilled.",
			],
			automations: [
				{
					name: "Check new invoices",
					prompt: "Every morning, run the rate check on invoices received since yesterday and open a case for anything above contract.",
					hour: 7,
				},
			],
			turns: [
				{
					hoursAgo: 170,
					user: UPGRADE_TEXT,
					create: done.map((d) => d.key),
					reply: "Six issues, one per workstream (#9 to #14), each starting from Efe's code. They don't depend on each other, so one session each, in parallel.",
				},
				{
					hoursAgo: 150,
					user: "Every morning at 7, check the new invoices and open a case for anything above contract.",
					// Kit prefill automations are always paused; the reply matches the "Daily · Paused" tab.
					reply: "Done. **Check new invoices** is set for 7:00 daily. It stays paused until you switch it on.",
				},
			],
			children: done.map(child),
		},
		...filler,
	],
	chats: old.chats,
};

writeFileSync(out, `${JSON.stringify(prefill, null, "\t")}\n`);
console.log("projects:", prefill.projects.length);
