# Demo 1 · Build: Efe's email becomes Waypoint

**Presenter:** Jess (GitHub) · **Tool:** the GitHub Copilot app (Waypoint runs inside it) · **Est.:** ~4:15 live, cap 5:00 (offline recording 2:18; narrated cut 2:43) · **Status:** draft, rewritten Dec 13, canvas prompts moved to the Project chat Dec 14 around Seth's new flow. Previous versions are in `archive\` (`.dec11.md`, `.dec12.md`).

> **In one line:** Jess asks the GitHub Copilot app for Efe's email; Work IQ brings back his zip and his Finance workbook. The app runs Efe's prototype, plans the upgrade and starts the sessions. Then, baking-show style, we open the Project where that work already finished, run the real Waypoint, watch its agents check an invoice, and see where the answers come from (Work IQ, Foundry IQ). Over to Kendra.

## Replay (offline, deterministic)

Everything on screen replays from data, so Seth or Jess can record a take by hand:

| Piece | How it replays | Owner |
|---|---|---|
| The GitHub Copilot app: prompts, replies, sessions, Projects, tour | Demo pack `toronto-ch2-1-v2` on kit v2.2 (see its `REPLAY.md`) | Pack session |
| Efe's email through Work IQ | The pack's `connectors.json` (connector replay); strict matching is a v2 kit request | Pack session / GitHub Copilot app Project |
| Waypoint (queue, rate check, agents, citations, Finance draft) | The real Waypoint in **demo mode**: in-memory store seeded from the Annterra bundle, a demo executor instead of Azure, Efe signed in, run on cue | Waypoint demo-mode session (`a9cce1e8`) |
| The data | One versioned Annterra bundle (`demo/annterra/manifest.json`, built from Efe's workbook) feeds Efe's app, Waypoint and both demo packs | Waypoint demo-mode session |

Launch for a take: start Waypoint demo mode and Efe's app once, then `pwsh demo1\reset-ch2-1.ps1` before every take (closes the demo app, resets Waypoint, relaunches the pack). Prompts and clicks: `demo1\packs\toronto-ch2-1-v2\REPLAY.md`. Beats 4–5 are typed in the Waypoint **Project chat** so the canvas stays visible on the right (Dec 14).

## Narrative arc

1. **Efe's email:** Jess requests Efe's email; Work IQ returns it, with his zipped app and his Finance workbook.
2. **It runs, then it plans:** a session unzips and runs Efe's app in the browser canvas; Annterra, $54,000 overbilled. Jess asks how to take it to production; the Project files the issues and starts sessions, one per workstream.
3. **One we finished earlier:** open the Waypoint Project where that work is done: the sessions, the merged PR, the daily automation. A short tour of the app.
4. **Waypoint, running:** every supplier, every invoice. Annterra's rate check, now in Waypoint. Jess runs the agents on an invoice; they gather evidence, record a case and draft the note to Finance for a person to approve.
5. **Where the answers come from:** Work IQ brought Efe's email into the work; Foundry IQ grounds the agents in the contracts: the citation opens Amendment 2's clause.
6. **Hand-off:** over to Kendra.

## Sketch (CutReady style)

| # | Time | Title | Narrative | Demo actions | Screen |
|---|---|---|---|---|---|
| 1 | 0:00–0:25 | Efe's email | "Remember Efe's rate check? He sent it to me this morning. I'll ask for it right here." As the result lands: "Work IQ found the email, with his app as a zip and the Finance workbook it reads." | In the GitHub Copilot app, type: "Find Efe's email about the Annterra rate check and get his attachments." The Work IQ tool call expands: from efe@caldova.com, the zip and `Annterra invoice export - Finance.xlsx`. | Copilot app chat, Work IQ result |
| 2 | 0:25–1:20 | It runs, then it plans | "First, let's see it run." As the canvas shows Annterra: "Same numbers as Efe's: three invoices since October, fifty-four thousand dollars overbilled." Then: "Now, it runs on a spreadsheet in someone's OneDrive. We want it built our production way: our database, our sign-in, the same API our agents use, our design." As the plan lands: "It read Efe's code, filed the issues, and split the work into sessions running in parallel." | The session unzips and runs Efe's app; the browser canvas shows Annterra, $54,000. Jess types the upgrade request to the Project. The Project replies with a short plan, files the issues (one per workstream, table below) and starts the child sessions. | Copilot app: browser canvas, Project, issues, sessions starting |
| 3 | 1:20–2:05 | One we finished earlier | "That takes a while, so here's one we finished earlier." On the Project overview: "Every session done, the pull request merged." On the automation: "And a check of the new invoices is set for seven every morning, ready to switch on." (The kit prefills automations as paused, so don't say it runs.) | Switch to the prefilled Waypoint Project: overview with all sessions Done, the merged PR, the daily automation. Open a session to show its work. | Copilot app: Project overview, sessions, PR, automations |
| 4 | 2:05–3:20 | Waypoint, running | "Here's Waypoint. Efe's app checked one supplier from one spreadsheet; Waypoint checks every supplier and every invoice." On the rate check: "And here's Efe's check: contracted three forty, billed three eighty-five since October." Run: "I'll have the agents check this invoice." As Activity moves: "Each expert gathers its own evidence: the contract, the invoice, the policy." On the case: "They recommend we recover eighteen thousand dollars, and they've drafted the note to Finance. Nothing goes out until a person approves it." | In the browser canvas (or full screen): the invoice queue, all suppliers, filter to Annterra. Open INV-ANN-2610: the rate-check panel. Start the run (on cue); Activity shows it queued, running, done. Open the case: recommendation, evidence, the Finance draft ("Drafted by efe@caldova.com"). | Waypoint: queue, invoice, Activity, case |
| 5 | 3:20–4:05 | Where the answers come from | "So where do these answers come from? Work IQ brought Efe's email and files straight into the work. And the agents are grounded in Foundry IQ, our contracts and policies." On the citation: "Every claim points to its source: here's Amendment 2, the new rate from October first." | On the case, open a citation: the Amendment 2 §2 text opens from the bundled document. Optional: cut back for a beat to the Work IQ result from beat 1. | Waypoint case citation; Copilot app (optional) |
| 6 | 4:05–4:15 | Hand-off | "Those agents run on every invoice, every day. Kendra?" | Hold on the case. | Waypoint |

Beats 2 and 4 carry the most new features; if the run goes long, cut the automation line in beat 3 first, then the optional cut-back in beat 5.

**Beat 2 workstreams** (the issues the Project files; each maps to part of Efe's code):

| Issue | From Efe's code | To production |
|---|---|---|
| Move invoices into the system of record | `invoices-excel.ts` (Excel connector, OneDrive workbook) | Postgres through the Waypoint API |
| Port the rate check to the API, with tests | `domain/rate-check.ts` (runs in the browser) | API service, unit tests on Efe's cases |
| Contracts as records | `data/contracts.ts` (hard-coded) | Contract records with documents |
| Caldova sign-in | Power Platform host | Entra sign-in, scoped API access |
| "Share with Finance" becomes a case | `services/finance-draft.ts` (Outlook draft) | A case with a recommendation and a draft that a person approves |
| Rebuild the screen in our design style | shadcn page, one route | Caldova design system: queue, invoice detail, rate-check panel |

## The data (one bundle, every screen)

The source is Efe's Finance workbook, `Annterra invoice export - Finance.xlsx` (fictional demo data, per its Export Info sheet). The bundle's manifest drives Efe's app, Waypoint demo mode, the GitHub Copilot app pack and the Foundry pack.

| Field | Value |
|---|---|
| Supplier | Annterra Pharma (internal ID `sup-016`, not shown) |
| Product | Tralvexa 20 mg, 30-count bottle (TRX-20-30) |
| Rate change | $3.85 → $3.40 per bottle from 1 Oct 2026 (MSA Amendment 2, signed 18 Sep) |
| Invoices | 7 monthly, INV-ANN-2606…2612 (Jun–Dec 2026), all billed $3.85, PO-CAL-24-1183 |
| Overbilled since 1 Oct | **$54,000** on 40,000 / 42,000 / 38,000 bottles: $18,000 / $18,900 / $17,100 |
| Dispositions | 2610 Recover (paid), 2611 Recover (approved for payment), 2612 Review (can still be stopped): $36,900 recover + $17,100 review |
| Signed-in user | Efe, efe@caldova.com |

## Claims vs. caveats

| Say | Don't say |
|---|---|
| "Work IQ found the email" while the tool result is on screen | That it searched all of Efe's mail live (it's replayed) |
| "Here's one we finished earlier" | That the beat 2 sessions built Waypoint in real time |
| "Same numbers as Efe's" while the canvas shows them | Any figure not on screen or not from the bundle |
| "They recommend we recover eighteen thousand dollars" on INV-ANN-2610's case | "Recover fifty-four thousand" (2612 is Review) |
| "The agents recommend, and a person approves" | That agents send email or pay anything |
| "Grounded in Foundry IQ"; "every claim points to its source" with a citation open | How the agents are built or deployed (Seth's segment) |
| (no model-picker line; the pack leaves the picker off screen) | "Fusion" as a model, "Auto picks the model" |

## Pre-flight

- [ ] Waypoint demo mode launched and reset; the queue shows Annterra; INV-ANN-2610's rate check matches the table above.
- [ ] `reset-ch2-1.ps1` relaunches the `toronto-ch2-1-v2` pack; the Waypoint Project is prefilled; no real network (network-off rehearsal passed).
- [ ] Do Not Disturb on; recording monitor free; 1920×1080.
- [ ] The on-cue run completes in 10–20 s with no failed rows; the Finance draft reads "Drafted by efe@caldova.com".
- [ ] A citation opens Amendment 2 §2 text.

## Open items

- **Kendra's topic:** the hand-off line is generic ("Those agents run on every invoice, every day"); tune it once her segment is set.
- **Jess or Seth for the IQ beat:** confirm Jess presents beat 5.
- **Kit v2:** strict connector matching (arguments, repeat policy, DP miss, deny unfixtured MCP) requested from the GitHub Copilot app Project; until it lands, the pack uses today's connector replay with one Work IQ call.
- **Pierce's throughput number:** still out; beat 3 could carry it.

## Recorded timings (Dec 13 take)

Recording `demo1\packs\toronto-ch2-1-v2\recordings\2026-12-14-014303.mp4`. Narrated cut `videos-dec13\ch2-1-narrated-v2.mp4`.

| # | Beat | Recorded |
|---|---|---|
| 1 | Efe's email | 15.9 s |
| 2 | It runs, then it plans | 35.0 s |
| 3 | One we finished earlier | 13.8 s |
| 4 | Waypoint, running | 50.3 s |
| 5 | Where the answers come from | 13.8 s |
| 6 | Hand-off | 4.0 s |
