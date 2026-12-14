# toronto-ch2-1 (beat 4, "Rewind a week"): learnings

Rebuilt on Dec 11 from the waypoint-ingest-derived pack (backup:
`..\archive\toronto-ch2-1.dec11`, ledger backup
`..\archive\github-fixtures.toronto-ch2-1.dec11`). Data is Efe's only:
Annterra Pharma Ltd, Tralvexa 20 mg, $3.85 -> $3.40 from 1 Oct 2026,
INV-ANN-2606..2612, result $3.40 / $3.85 / $54,000.

## Beats (drill `20261211-233031-b42d4a`, OCR waits swapped for holds)

| Beat | What's on screen | Drill |
| --- | --- | --- |
| 1 · Efe's zip arrives | Project chat: `supplier-rate-check-source.zip`, the repo from the production template | 4.3 s |
| 2 · One issue per workstream | Issues list, #9-#14 | 4.2 s |
| 3 · One request, six sessions | Jess types one request; plan; "Auto picks the model for each; #14 runs on MAI Code 2"; Overview with Working 6 | 19.2 s |
| 4 · Run it and check Efe's numbers | #14 session; Jess asks it to run; canvas maximized before reading; Annterra $3.40 / $3.85 / $54,000; minimize; Efe's app vs rebuilt table | 36.8 s |
| 5 · The PR | PR #7 opened from the session; closes #14; author `caldova/waypoint` (not the presenter) | 4.4 s |
| 6 · All six done | Project "All six are done" list beside the matching-numbers table | 5.6 s |

About 75 s plus setup, well under the 2:10 budget.

## What we learned (pack mechanics)

| # | Learning | What we did |
| --- | --- | --- |
| 1 | **A locked PC records black.** OCR crops and screen capture of the target monitor are all black while `LogonUI` runs; the recorder doesn't flag it, and the OCR wait just reads "". | Check `Get-Process LogonUI` before check/record. Drills with DOM waits only still pass while locked. |
| 2 | Child-session shells over ~30 s move to the background and the replay then sees `system_notification` prompts (DP120/DP121). | Every scripted `Start-Sleep` is <= 26 s. |
| 3 | The Issues page opens on "Assigned to me", a query the routes didn't cover, so the ledger served old issues. | routes.json has the `assignee:@me` inbox query too. |
| 4 | All six children finished in ~26 s, so #14's canvas would have run before we watched it. | #14 is two phases: build (ends "Ready to run it in the browser canvas…"), then run, typed by Jess in beat 4. The run is what the audience sees. |
| 5 | Opening a session from the Project opens it inside the right panel's Overview tab; the canvas becomes a tab there. After Minimize, click tab "Overview" to get the session chat back. Clicking Overview again does **not** return to the session list. | Beat 4 clicks Overview after Minimize; beat 6 ends on the chat + table, not the list. |
| 6 | `expect.prompts` takes the rule key (PROJECT / RUN), not the whole typed text (DP114). | Fixed. |
| 7 | The model picker has a "Copilot Fusion" toggle and no "Auto" entry offline. | Auto is claimed only through the Project's own sentence; the picker isn't shown. Never say "Fusion". |
| 8 | The repo Code view doesn't render offline; the template is shown via the Project's text, not the repo page. | Kit gap: v2 request. |
| 9 | Narrow (unmaximized) canvas wraps "Overbilled since Oct 1". | Maximize right after the canvas tab, before any read. |
| 10 | Waiting for "Ready to run it…" in beat 4 was ~12 s of a busy (not frozen) session. | Write step trimmed from 14 s to 8 s. |

## Recording critique

Pending: the PC stayed locked, so check/record could not run (see the
rehearsal log).