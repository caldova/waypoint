# Ch2-1 "Build" replay card (Jess, cap 5:00)

```powershell
# Waypoint demo mode: launch, then reset before every take (caldova/waypoint, branch sethjuarez/demo-annterra-offline-mode, draft PR #54)
cd $env:USERPROFILE\.copilot\copilot-worktrees\caldova_waypoint\sethjuarez-probable-happiness
pwsh demo/run-demo.ps1      # prints the URL: web http://127.0.0.1:5173, API http://127.0.0.1:8000
pwsh demo/reset-demo.ps1    # or: Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/demo/reset
```

Pack: `$env:USERPROFILE\.copilot\session-state\3ee5922a-a02a-4e94-929b-75db69a0e0ed\files\toronto\demo1\packs\toronto-ch2-1-v2`
Kit: `$env:USERPROFILE\GHCP-Demo-Kit\v2.2\x64` (the pack needs v2+ for the strict Work IQ match). All offline: the app is signed in as Jess. In Waypoint, the user is Efe (efe@caldova.com) and the business date is 5 Jan 2027.

## 1. Launch (in this order, each in its own window)

```powershell
# a) Waypoint demo mode (above). Leave it running; reset it before every take.

# b) Efe's app on :5179 (leave it running)
cd $env:USERPROFILE\.copilot\session-state\3ee5922a-a02a-4e94-929b-75db69a0e0ed\files\toronto\rehearsal\supplier-rate-check
npx vite --port 5179 --strictPort

# c) The demo app (an isolated copy; it doesn't touch your own Copilot app)
& "$env:USERPROFILE\GHCP-Demo-Kit\v2.2\x64\github.exe" --demo "$env:USERPROFILE\.copilot\session-state\3ee5922a-a02a-4e94-929b-75db69a0e0ed\files\toronto\demo1\packs\toronto-ch2-1-v2"
```

Before going on, check that http://localhost:5179 shows Annterra at $54,000 and http://127.0.0.1:5173 shows the invoice queue.

## 2. Prompts in order

Copy them exactly: the replay matches them character for character. Don't type in beat 3.

| Beat | Where / clicks | Type this | What it shows | Pause |
|---|---|---|---|---|
| 1 · Efe's email | Before you start, close the right panel (**Toggle panel**, top right) so the empty Overview isn't on screen. Click Project **Efe's rate check**. When the attachments appear, click **Toggle panel** again. | `Find Efe's email about the Annterra rate check and get his attachments.` | "Work IQ · Retrieve", Efe Abugo (efe@caldova.com), `supplier-rate-check-source.zip` and `Annterra invoice export - Finance.xlsx`, then a **Run Efe's rate check** session card. | 1–2 s on the attachments |
| 2a · It runs | Click the **Run Efe's rate check** card and wait for "Ready to open in the browser canvas". Click the **Overview** breadcrumb, then type in the Project chat (main composer). | `Run it in the browser canvas.` | A `localhost:5179` tab: click it, then **Maximize panel**. Annterra: $3.40 contracted, $3.85 billed, **$54,000** overbilled on 3 invoices. | 2–3 s on the numbers |
| 2b · It plans | **Minimize panel**, then the **Overview** tab. Click **Efe's rate check**. | `Plan how to take Efe's app to production: our database, our sign-in, the same API our agents use, and our design system. File the issues and start a session for each.` | The plan table (#9–#14), "one session each, in parallel", then "Six sessions are running, one per issue." Overview: **Working 6**. | 2–3 s on Overview |
| 3 · One we finished earlier | Click Project **Waypoint**. Click **Rebuild the screen in our design style**: the chat says "PR #7 is merged". Click the **Overview** breadcrumb to leave the session. Open the Project's **Automations** tab (top right, next to Overview and Library; not the sidebar's Automations page): "Check new invoices", Daily · Paused (kit prefill automations are always paused, and the chat reply says so). The Project chat stays on the left; type beat 4 there. | none | Done 6, merged PR #7, the daily automation. | about 2.5 s per surface |
| 4a · Waypoint running | The Waypoint **Project chat** (main composer, left), the same as 2a. Nothing is typed in a session. | `Run Waypoint in demo mode in the browser canvas.` | A `127.0.0.1:5173` tab opens on the right: click it and leave it there, beside the chat (don't maximize). The queue opens on Annterra, INV-ANN-2610. | 2 s |
| 4b · On-cue agent run | Same Project chat; the canvas stays visible on the right. | `Have the agents check INV-ANN-2610.` | The agent clicks **Run assurance…**, then **Start assurance run**. Activity goes Running 1/2, then 2/2, then Completed (about 16 s; talk over it). Then the case: **Recover $18,000.00**, 5 cited clauses. The chat says "…nothing goes out until a person approves it." | 2.5 s on the case |
| 5 · Where the answers come from | Same Project chat; canvas still on the right. | `Show me where the contracted rate comes from.` | The agent opens the **MSA Amendment 2** document: effective 2026-10-01; it scrolls to **2. Unit price change** (USD 3.85 to USD 3.40 a bottle from 1 Oct 2026) with an amber highlight of about 2.6 s, so read the clause as soon as it lands (Work IQ / Foundry IQ). | 3 s |
| 6 · Hand-off | none | none | Hold on the citation and hand off to Kendra. | 4 s |

Narrate only INV-ANN-2610's **$18,000** recovery. Don't say "$54,000 recover": $54,000 is the overbilled total across 3 invoices (Efe's app, and the Waypoint drawer header).

The numbers: $3.40 contracted from 1 Oct 2026; $3.85 billed. Quantities 40,000 / 42,000 / 38,000 give $18,000 / $18,900 / $17,100, $54,000 in total. INV-ANN-2610 and 2611 are Recover; 2612 is Review.

## 3. Between takes

1. Close the demo app window. Each `--demo` launch starts from a clean, prefilled state.
2. Run `pwsh demo/reset-demo.ps1` and reload any Waypoint tab.
3. Efe's app needs no reset.

## 4. If something goes wrong

- A reply says "Sorry, I didn't quite catch that": the typed text drifted from the table. Retype it exactly.
- No `localhost:5179` tab: Efe's app isn't running (1b).
- The assurance run doesn't start: Waypoint wasn't reset, or the canvas was hidden when you sent beat 4b. Keep the `127.0.0.1:5173` tab showing on the right from 4a through 5.
- Model picker: this offline kit lists only Claude Sonnet 5 (no Auto). Don't open it on stage, and don't claim Auto: nothing on screen shows it until the kit supports it.

## Status

Green on kit v2.2 (Dec 14), with beats 4–5 typed in the Waypoint Project chat and the canvas on the right: check run `20261214-134450-a9d730`, record run `20261214-134956-486cd5`. Beat times are 15.5 s, 34.7 s, 12.7 s, 37.6 s, 7.4 s and 4 s: about 1:58 of screen time, leaving about 3:00 for narration and pauses within the 5:00 cap. Reference take: `recordings\2026-12-14-214957.mp4` (118.1 s; recordings stay out of git). The only still stretch over 3 s that isn't a planned hold is the assurance run (about 10 s), where the elapsed timer and the expert bar keep moving: talk over it. Turn on Windows Do Not Disturb before you record.

Two fixture choices keep beat 3 stable. PR #7's title equals the #14 session title ("Rebuild the screen in our design style"), because the app sometimes retitles a PR-linked session with its PR's title. And the prefilled automation reply says it's paused, because the kit always prefills automations as paused.