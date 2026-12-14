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
