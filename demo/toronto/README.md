# Toronto keynote demos (FY27 Frontier Tour, Ch2)

Demo assets for the Waypoint keynote segments. They run fully offline against Waypoint's demo mode (`demo/run-demo.ps1`).

| Path | What |
|---|---|
| `ch2-1-build-github.md` | Ch2-1 run sheet (GitHub Copilot app, Jess): story, beats, claims, pre-flight |
| `ch2-3-tune-foundry.md` | Ch2-3 run sheet (Foundry, Seth) |
| `toronto-ch2-1-v2/` | GHCP Demo Kit pack for Ch2-1 (`toronto-ch2-1-v2`). Prompts and clicks: `toronto-ch2-1-v2/REPLAY.md` |
| `github-fixtures/toronto-ch2-1/` | Replayed GitHub data (issues, PRs) the pack points at via `githubFixtures` |
| `reset-ch2-1.ps1` | One command per take: closes the demo app, resets Waypoint, checks Efe's app, relaunches the pack |
| `narration/` | Ch2-1 narrated-cut script, talk track, voice settings and builder. Voice takes and videos are not in git (videos are in OneDrive `Events\2026\AITour28\`) |

## A take

```powershell
pwsh demo/run-demo.ps1                       # Waypoint demo mode, http://127.0.0.1:5173 (leave running)
# Efe's app on :5179 (leave running): npx vite --port 5179 --strictPort in supplier-rate-check
pwsh demo/toronto/reset-ch2-1.ps1            # before every take
```

Needs GHCP Demo Kit v2.2 at `%USERPROFILE%\GHCP-Demo-Kit\v2.2\x64` (`-Kit` to override).
The pack's `.check` runs and recordings are not committed; run `demo-pack-record.exe check` before recording from this copy.

## Building the Big Copilot version

Big Copilot (`marketing/bigcopilot`) replays a capture of the live app, not this pack, so the pack is the spec for that capture:

| Big Copilot needs | Take it from |
|---|---|
| The presenter's prompts, word for word, and what each beat shows | `toronto-ch2-1-v2/REPLAY.md`, `toronto-ch2-1-v2/beats.json` (`type.text`) |
| What each turn answers (tool rows, replies, canvas actions) | `toronto-ch2-1-v2/rules.json` (generated from `gen/`) |
| Efe's email and attachments, the sidebar's PRs and issues | `toronto-ch2-1-v2/connectors.json`, `toronto-ch2-1-v2/repo/`, `github-fixtures/toronto-ch2-1/` |
| A backend that answers the same way every take | Waypoint demo mode (`demo/run-demo.ps1`, reset with `POST /api/demo/reset`) and Efe's app on :5179 |
| What may be said, and the beat timings | `ch2-1-build-github.md` |

Capture against Waypoint demo mode (reset first) so the recorded turns match the pack. Beats 4–5 are typed in the Waypoint Project chat, not a sub-session, so the canvas stays visible.
