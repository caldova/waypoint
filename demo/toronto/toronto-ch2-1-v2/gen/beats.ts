// Generates ../beats.json. Run from the pack folder: bun gen\beats.ts
// Toronto Ch2-1 "Build" (Jess, cap 5:00). Typed text must contain rules.ts keys character for character.
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { CHECK, EMAIL, OPEN_EFE, SOURCE, UPGRADE, WAYPOINT } from "./rules";

const out =
	process.argv[2] ?? fileURLToPath(new URL("../beats.json", import.meta.url));

const WAYPOINT_TAB = process.env.WAYPOINT_TAB ?? "127.0.0.1:5173";
const EMAIL_TEXT = `${EMAIL} and get his attachments.`;
const OPEN_EFE_TEXT = `${OPEN_EFE}.`;
const UPGRADE_TEXT = `${UPGRADE}: our database, our sign-in, the same API our agents use, and our design system. File the issues and start a session for each.`;
const WAYPOINT_TEXT = `${WAYPOINT}.`;
const CHECK_TEXT = `${CHECK}.`;
const SOURCE_TEXT = `${SOURCE}.`;
const SCREEN_TITLE = "Rebuild the screen in our design style";
const canvasHost = { testId: "browser-preview-native-host", nth: -1 };
const composer = { role: "textbox", name: "Message", nth: -1 };
const mainComposer = { role: "textbox", name: "Message", nth: 0 };
const type = (text: string) => [
	{ click: composer },
	{ type: "text", target: composer, text, cps: 60 },
	{ press: "Enter" },
];
const maximize = [{ click: { role: "button", name: "Maximize panel" } }];
const minimize = [
	{ click: { role: "button", name: "Minimize panel" } },
	{ click: { role: "tab", name: "Overview" } },
];
// Beats 4-5 type in the Waypoint Project chat (main composer); the canvas stays open beside it.
const typeMain = (text: string) => [
	{ click: mainComposer },
	{ type: "text", target: mainComposer, text, cps: 60 },
	{ press: "Enter" },
];
const ocr = (screen: string[], timeoutMs = 30000) => ({
	wait: { screen, in: canvasHost, timeoutMs },
});

const beats = {
	setup: [
		{ wait: { quietMs: 800, idle: true } },
		// Open on the full-width chat: a fresh Project's Overview panel is empty.
		{ click: { role: "button", name: "Toggle panel" } },
		{ wait: { ms: 500 } },
	],
	beats: [
		{
			name: "1 · Efe's email",
			budgetMs: 40000,
			expect: {
				text: ["efe@caldova.com", "Annterra invoice export - Finance.xlsx"],
				prompts: [EMAIL],
			},
			steps: [
				{ click: { text: "Efe's rate check", exact: true } },
				...type(EMAIL_TEXT),
				{ wait: { text: "Annterra invoice export - Finance.xlsx", timeoutMs: 30000 } },
				{ hold: 1500 },
				{ click: { role: "button", name: "Toggle panel" } },
				{ wait: { text: "Run Efe's rate check", timeoutMs: 15000 } },
			],
		},
		{
			name: "2 · It runs, then it plans",
			budgetMs: 120000,
			expect: { text: ["Six sessions are running"], prompts: [OPEN_EFE, UPGRADE] },
			steps: [
				{ click: { text: "Run Efe's rate check", exact: true } },
				{ wait: { text: "Ready to open in the browser canvas", timeoutMs: 30000 } },
				{ hold: 1500 },
				{ click: { role: "button", name: "Overview", exact: true } },
				{ click: mainComposer },
				{ type: "text", target: mainComposer, text: OPEN_EFE_TEXT, cps: 60 },
				{ press: "Enter" },
				{ click: { role: "tab", name: "localhost:5179" } },
				...maximize,
				ocr(["Annterra", "$3.40", "$3.85", "$54,000"], 60000),
				{ hold: 2500 },
				...minimize,
				{ click: { text: "Efe's rate check", exact: true } },
				...type(UPGRADE_TEXT),
				{ wait: { text: "one session each, in parallel", timeoutMs: 30000 } },
				{ wait: { text: "Six sessions are running", timeoutMs: 30000 } },
				{ hold: 1500 },
				{ click: { role: "tab", name: "Overview" } },
				{ hold: 2500 },
			],
		},
		{
			name: "3 · One we finished earlier",
			budgetMs: 60000,
			expect: { text: ["Check new invoices"] },
			steps: [
				{ click: { text: "Waypoint", exact: true } },
				{ wait: { text: SCREEN_TITLE } },
				{ hold: 2500 },
				{ click: { text: SCREEN_TITLE, exact: true } },
				{ wait: { text: "PR #7 is merged" } },
				{ hold: 2500 },
				// Leave the #14 drill-down so nothing is typed there; the right panel goes back to the session list.
				{ click: { role: "button", name: "Overview", exact: true } },
				// The Project's tab, not the sidebar's app-wide Automations page (same text; the tab label is truncated).
				{ click: { role: "tab", name: "Automations" } },
				{ wait: { text: "Check new invoices" } },
				// The Project chat is already showing beside the tab, so beat 4 types straight away.
				{ hold: 2500 },
			],
		},
		{
			name: "4 · Waypoint, running",
			budgetMs: 120000,
			expect: { text: ["until a person approves it"], prompts: [WAYPOINT, CHECK] },
			steps: [
				...typeMain(WAYPOINT_TEXT),
				{ click: { role: "tab", name: WAYPOINT_TAB } },
				ocr(["Annterra", "INV-ANN-2610"], 60000),
				{ hold: 2000 },
				...typeMain(CHECK_TEXT),
				ocr(["Running"], 30000),
				ocr(["Recover", "$18,000"], 60000),
				{ wait: { text: "until a person approves it", timeoutMs: 30000 } },
				{ hold: 2500 },
			],
		},
		{
			name: "5 · Where the answers come from",
			budgetMs: 60000,
			expect: { text: ["Amendment 2"], prompts: [SOURCE] },
			steps: [
				...typeMain(SOURCE_TEXT),
				ocr(["MSA Amendment 2", "3.40"], 30000),
				{ hold: 3000 },
			],
		},
		{
			name: "6 · Hand-off",
			budgetMs: 15000,
			expect: { text: ["Amendment 2"] },
			steps: [{ hold: 4000 }],
		},
	],
};

writeFileSync(out, `${JSON.stringify(beats, null, "\t")}\n`);
