// Generates ../rules.json. Run from the pack folder: bun gen\rules.ts
// Toronto Ch2-1 "Build": Efe's email through Work IQ, his app running in the browser canvas, the upgrade
// plan (six issue sessions), then Waypoint demo mode in the browser canvas with an on-cue agent run.
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const out =
	process.argv[2] ?? fileURLToPath(new URL("../rules.json", import.meta.url));

// Waypoint demo mode (session a9cce1e8). Override once the port and refs are known.
const WAYPOINT_HOME = process.env.WAYPOINT_HOME ?? "http://127.0.0.1:5173/";
const WAYPOINT_URL = process.env.WAYPOINT_URL ?? `${WAYPOINT_HOME}invoices?invoice=INV-ANN-2610`;
const GATE_QUEUE = process.env.GATE_QUEUE ?? "INV-ANN-2610";
const GATE_INVOICE = process.env.GATE_INVOICE ?? "Run assurance opened";
const GATE_START = process.env.GATE_START ?? "Assurance run started";
const GATE_RUNNING = "Experts still working";
const GATE_FINISHED = "Assurance run finished";
const GATE_DONE = process.env.GATE_DONE ?? "Recover $18,000.00";
const GATE_CITE_LINK = process.env.GATE_CITE_LINK ?? "Amendment 2 opened";
const GATE_CITATION = process.env.GATE_CITATION ?? "USD 3.40";
// The confirm dialog, the decision drawer and the citation preview render after a click or navigation,
// and read_page truncates its text before the drawer. These wait for the element and return its text.
const waitFor = (find: string, found: string, missing: string) =>
	`for (let i = 0; i < 100; i++) { const el = ${find}; if (el) { ${found} } await new Promise((r) => setTimeout(r, 100)); } return '${missing}';`;
// Beats 4-5 run in the Waypoint Project chat with the canvas beside it (not maximized), so buttons are found
// by their text rather than read_page refs probed at the maximized width. No powershell in the Project chat.
const buttons = "[...document.querySelectorAll('button,a,[role=button],[role=link]')]";
const JS_RUN = waitFor(
	`${buttons}.find((b) => b.textContent.trim().startsWith('Run assurance'))`,
	"el.click(); return 'Run assurance opened on INV-ANN-2610';",
	"Run assurance not found",
);
const JS_CITE = waitFor(
	`(() => { const d = [...document.querySelectorAll('[role=dialog]')].find((x) => x.innerText.includes('Recover $18,000.00')); return ${buttons}.find((b) => b.innerText.includes('MSA Amendment 2') && (!d || d.contains(b))); })()`,
	"el.click(); return 'Amendment 2 opened';",
	"Amendment 2 not found",
);
// The run takes about 16 s; two in-page waits of 9 s each keep every call under its 12 s timeout.
const pause = (s: number, done: string) =>
	`await new Promise((r) => setTimeout(r, ${s * 1000})); return '${done}';`;
const JS_START = waitFor(
	"[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Start assurance run')",
	"el.click(); return 'Assurance run started on INV-ANN-2610';",
	"Start button not found",
);
const JS_DECISION = waitFor(
	"[...document.querySelectorAll('[role=dialog]')].find((d) => d.innerText.includes('Recover $18,000.00'))",
	"return el.innerText.slice(0, 600);",
	"Decision not shown",
);
const JS_PREVIEW = waitFor(
	"[...document.querySelectorAll('[role=dialog]')].find((d) => (d.getAttribute('aria-label') || '').startsWith('Preview'))",
	"const t = el.innerText; const i = t.indexOf('USD 3.40'); return t.slice(0, 40) + ' ... ' + t.slice(Math.max(0, i - 120), i + 160);",
	"Preview not open",
);
const EFE_URL = "http://localhost:5179/";
// Efe's app renders its totals after loading the workbook; read_page can run first.
const JS_EFE = waitFor(
	"document.body && document.body.innerText.includes('54,000') ? document.body : null",
	"return el.innerText.slice(0, 800);",
	"Totals not shown",
);
export const WORKIQ_TOOL = "cc-bEMk-Wo2Cycw97J--retrieve";

const call = (id: string, name: string, args: unknown) => ({
	id,
	type: "function",
	function: { name, arguments: JSON.stringify(args) },
});
const sh = (id: string, command: string, description: string) =>
	call(id, "powershell", { command, description });
const say = (content: string, tool_calls?: unknown[]) => ({
	role: "assistant",
	content,
	...(tool_calls ? { tool_calls } : {}),
});
const rule = (
	key: string,
	response: unknown,
	extra: Record<string, unknown> = {},
) => ({ lastUserMessageIncludes: key, ...extra, response, once: true });
const gate = (toolName: string, contentIncludes: string) => ({
	afterToolResult: { toolName, contentIncludes },
});
const act = (id: string, instanceId: string, actionName: string, input: unknown) =>
	call(id, "invoke_canvas_action", { instanceId, actionName, input });

// Typed prompts (beats.ts types sentences that contain these character for character).
export const EMAIL = "Find Efe's email about the Annterra rate check";
export const RUN_EFE = "Unzip Efe's app from inbox and check it serves";
export const OPEN_EFE = "Run it in the browser canvas";
export const UPGRADE = "Plan how to take Efe's app to production";
export const WAYPOINT = "Run Waypoint in demo mode in the browser canvas";
export const CHECK = "Have the agents check INV-ANN-2610";
export const SOURCE = "Show me where the contracted rate comes from";

const rules: unknown[] = [
	// Beat 1: Efe's email through Work IQ (one call).
	rule(
		EMAIL,
		say("", [call("call_e1", "tool_search_tool", { limit: 5, pattern: "retrieve" })]),
	),
	rule(
		EMAIL,
		say("Searching your mail with Work IQ.", [
			call("call_e2", WORKIQ_TOOL, {
				capabilities: [{ name: "Email" }],
				query: "Efe Annterra rate check attachments",
				timeZone: "America/Toronto",
			}),
		]),
		{ afterToolName: "tool_search_tool" },
	),
	rule(
		EMAIL,
		say(
			"Found it. **Efe Abugo** (efe@caldova.com) sent it this morning: *Annterra rate check: my app and the Finance export*. Two attachments:\n\n- `supplier-rate-check-source.zip`: his app\n- `Annterra invoice export - Finance.xlsx`: the Finance workbook it reads\n\nBoth are in `inbox/`. Starting a session to unzip his app and run it.",
			[
				call("call_e3", "create_session", {
					kickoff: { mode: "interactive", prompt: `${RUN_EFE}.` },
					name: "Run Efe's rate check",
					...(process.env.PROJECT_ID ? { project_id: process.env.PROJECT_ID } : {}),
				}),
			],
		),
		{ afterToolName: WORKIQ_TOOL },
	),
	rule(EMAIL, say("Efe's app is starting in its own session."), {
		afterToolName: "create_session",
	}),

	// Beat 2a: the session unzips and runs Efe's app.
	rule(
		RUN_EFE,
		say("Unzipping Efe's app.", [
			sh(
				"call_r1",
				"Expand-Archive -Force 'inbox\\supplier-rate-check-source.zip' efe; Get-ChildItem efe\\supplier-rate-check -Name | Select-Object -First 8",
				"Unzip supplier-rate-check-source.zip",
			),
		]),
	),
	rule(
		RUN_EFE,
		say("It's a Vite app reading the Finance workbook.", [
			sh(
				"call_r2",
				`$r = Invoke-WebRequest ${EFE_URL} -UseBasicParsing -TimeoutSec 10; "Supplier Rate Check: HTTP $($r.StatusCode) at ${EFE_URL}"`,
				"Check Efe's app is serving",
			),
		]),
		{ afterToolName: "powershell" },
	),
	rule(
		RUN_EFE,
		say("Efe's app is serving on port 5179. Ready to open in the browser canvas."),
		{ afterToolName: "powershell" },
	),
	rule(
		OPEN_EFE,
		say("Opening Efe's app in the browser canvas.", [
			call("call_r3", "open_canvas", {
				canvasId: "browser",
				instanceId: "efe-app",
				input: { url: EFE_URL },
			}),
		]),
	),
	rule(OPEN_EFE, say("", [act("call_r4", "efe-app", "evaluate_javascript", { script: JS_EFE, timeout_ms: 12000 })]), {
		afterToolName: "open_canvas",
	}),
	rule(
		OPEN_EFE,
		say(
			"Efe's app runs. Annterra Pharma, since 1 Oct:\n\n| | |\n|---|---|\n| Contracted | $3.40 |\n| Billed | $3.85 |\n| Overbilled | **$54,000** on 3 invoices |",
		),
		gate("invoke_canvas_action", "54,000"),
	),

	// Beat 2b: the upgrade plan, six issues, six sessions.
];

type Stream = {
	issue: number;
	title: string;
	key: string;
	read: string;
	plan: string;
	done: string;
	sleep: number;
	model?: string;
};

const streams: Stream[] = [
	{
		issue: 9,
		title: "Move invoices to the system of record",
		key: "Move the invoices from the Excel workbook into Postgres behind the Waypoint API",
		read: "src\\data\\invoices-excel.ts",
		plan: "Efe reads invoices from the Finance workbook in OneDrive. Moving that to Postgres behind the Waypoint API.",
		done: "Invoices come from Postgres through the Waypoint API; the workbook read is gone.",
		sleep: 20,
	},
	{
		issue: 10,
		title: "Port the rate check to the API, with tests",
		key: "Port the rate check to the API with tests on Efe's cases",
		read: "src\\domain\\rate-check.ts",
		plan: "Efe's rate check runs in the browser. Porting it to an API service, with his cases as the tests.",
		done: "The rate check runs in the API; its tests use Efe's cases.",
		sleep: 22,
	},
	{
		issue: 11,
		title: "Contracts as records",
		key: "Make the contracts records with their documents",
		read: "src\\data\\contracts.ts",
		plan: "Efe's contracts are hard-coded. Making them records, each with its documents.",
		done: "Contracts are records with their documents, including Amendment 2.",
		sleep: 18,
	},
	{
		issue: 12,
		title: "Caldova sign-in",
		key: "Put the app behind Caldova sign-in",
		read: "package.json",
		plan: "Efe's app runs in a Power Platform host. Adding Entra sign-in and scoped API access.",
		done: "Every route sits behind Caldova sign-in with scoped API access.",
		sleep: 24,
	},
	{
		issue: 13,
		title: "\"Share with Finance\" becomes a case",
		key: "Make Share with Finance create a case",
		read: "src\\services\\finance-draft.ts",
		plan: "Efe's button drafts an Outlook email. Turning it into a case: a recommendation and a draft a person approves.",
		done: "\"Share with Finance\" opens a case with a draft for a person to approve.",
		sleep: 21,
	},
	{
		issue: 14,
		title: "Rebuild the screen in our design style",
		key: "Rebuild the rate-check screen in our design style",
		read: "src\\App.tsx",
		plan: "Efe's page is one shadcn route. Rebuilding it in the Caldova design system: queue, invoice detail, rate-check panel.",
		done: "The queue, invoice detail and rate-check panel use the Caldova design system.",
		sleep: 25,
		model: "mai-code-2",
	},
];

const kickoff = (s: Stream) =>
	call(`call_p${s.issue}`, "open_issue_session", {
		repo_full_name: "caldova/waypoint",
		issue_number: s.issue,
		issue_title: s.title,
		coordinate_with_creator: true,
		kickoff: {
			prompt: `${s.key}. Start from Efe's code in prototype/supplier-rate-check and follow AGENTS.md.`,
			mode: "interactive",
			...(s.model ? { model: s.model } : { model: "auto", auto_tier: "balance" }),
		},
	});

rules.push(
	rule(
		UPGRADE,
		say(
			"I read Efe's code. One issue per workstream, each starting from his code:\n\n| Issue | From Efe's code | To production |\n|---|---|---|\n| **#9** Move invoices to the system of record | `invoices-excel.ts` | Postgres through the Waypoint API |\n| **#10** Port the rate check to the API, with tests | `domain/rate-check.ts` | API service, tests on Efe's cases |\n| **#11** Contracts as records | `data/contracts.ts` | Records with documents |\n| **#12** Caldova sign-in | Power Platform host | Entra sign-in, scoped API access |\n| **#13** \"Share with Finance\" becomes a case | `finance-draft.ts` | A case a person approves |\n| **#14** Rebuild the screen in our design style | One shadcn page | Caldova design system |\n\nThey don't depend on each other, so one session each, in parallel.",
			streams.map(kickoff),
		),
	),
	rule(UPGRADE, say("Six sessions are running, one per issue."), {
		afterToolName: "open_issue_session",
	}),
);

for (const s of streams) {
	rules.push(
		rule(
			s.key,
			say(s.plan, [
				sh(
					`call_w${s.issue}_1`,
					`Start-Sleep -Seconds ${s.sleep}; Get-Content prototype\\supplier-rate-check\\${s.read} | Select-Object -First 12`,
					`Read ${s.read.replaceAll("\\", "/")}`,
				),
			]),
		),
		rule(s.key, say(s.done), { afterToolName: "powershell" }),
	);
}

// Beats 4-5: Waypoint demo mode in the browser canvas, typed in the Waypoint Project chat (main composer), the
// same pattern as beat 2a. The canvas opens on the right beside the chat and stays visible while the agent drives it.
rules.push(
	rule(
		WAYPOINT,
		say("Waypoint's demo mode is running locally, signed in as Efe. Opening Annterra's INV-ANN-2610 in the browser canvas.", [
			call("call_v2", "open_canvas", {
				canvasId: "browser",
				instanceId: "waypoint-demo",
				input: { url: WAYPOINT_URL, title: "Waypoint" },
			}),
		]),
	),
	rule(WAYPOINT, say("", [act("call_v3", "waypoint-demo", "read_page", {})]), {
		afterToolName: "open_canvas",
	}),
	rule(
		WAYPOINT,
		say("INV-ANN-2610 from Annterra Pharma: no decision yet. Assurance hasn't run on it."),
		gate("invoke_canvas_action", GATE_QUEUE),
	),
	rule(
		CHECK,
		say("Opening INV-ANN-2610 in Waypoint.", [
			act("call_c1", "waypoint-demo", "evaluate_javascript", { script: JS_RUN, timeout_ms: 12000 }),
		]),
	),
	rule(
		CHECK,
		say("Starting assurance on INV-ANN-2610.", [
			act("call_c3", "waypoint-demo", "evaluate_javascript", { script: JS_START, timeout_ms: 12000 }),
		]),
		gate("invoke_canvas_action", GATE_INVOICE),
	),
	rule(
		CHECK,
		say("The experts are checking it now.", [
			act("call_c4", "waypoint-demo", "evaluate_javascript", { script: pause(9, GATE_RUNNING), timeout_ms: 12000 }),
		]),
		gate("invoke_canvas_action", GATE_START),
	),
	rule(
		CHECK,
		say("", [act("call_c5", "waypoint-demo", "evaluate_javascript", { script: pause(9, GATE_FINISHED), timeout_ms: 12000 })]),
		gate("invoke_canvas_action", GATE_RUNNING),
	),
	rule(
		CHECK,
		say("Done. Opening the decision.", [
			act("call_c6", "waypoint-demo", "navigate_page", { url: WAYPOINT_URL }),
		]),
		gate("invoke_canvas_action", GATE_FINISHED),
	),
	rule(
		CHECK,
		say("", [act("call_c7", "waypoint-demo", "evaluate_javascript", { script: JS_DECISION, timeout_ms: 12000 })]),
		{ afterToolName: "invoke_canvas_action" },
	),
	rule(
		CHECK,
		say(
			"The agents recommend recovering **$18,000** on INV-ANN-2610: billed $3.85 a bottle after the contract moved to $3.40. The Finance draft is ready, and nothing goes out until a person approves it.",
		),
		gate("invoke_canvas_action", GATE_DONE),
	),
	rule(
		SOURCE,
		say("Finding the clause behind $3.40. Opening the contract it cites.", [
			act("call_s1", "waypoint-demo", "evaluate_javascript", { script: JS_CITE, timeout_ms: 12000 }),
		]),
	),
	rule(
		SOURCE,
		say("", [act("call_s2", "waypoint-demo", "evaluate_javascript", { script: JS_PREVIEW, timeout_ms: 12000 })]),
		gate("invoke_canvas_action", GATE_CITE_LINK),
	),
	rule(
		SOURCE,
		say("MSA Amendment 2, section 2: $3.40 a bottle for product delivered from 1 Oct 2026."),
		gate("invoke_canvas_action", GATE_CITATION),
	),
	{ lastUserMessageIncludes: "session result(s) are ready", response: say("") },
	{ lastUserMessageIncludes: "has finished processing", response: say("") },
);

writeFileSync(out, `${JSON.stringify(rules, null, "\t")}\n`);
console.log("rules:", rules.length);
