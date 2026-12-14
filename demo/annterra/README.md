# Annterra bundle and offline Waypoint

This folder is the canonical data for the Ch2-1 Annterra story. Waypoint can also run fully offline
from it: in-memory store, pinned business clock, no Azure, and the same screens every time.

## Run it

```pwsh
pwsh demo/run-demo.ps1      # API http://127.0.0.1:8000, web http://127.0.0.1:5173 (prints the URL)
pwsh demo/reset-demo.ps1    # back to the seeded state; reload the browser tab afterwards
```

`run-demo.ps1` writes logs to `%TEMP%\waypoint-offline\`. Ctrl+C stops both processes.
The reset is also available as `POST http://127.0.0.1:8000/api/demo/reset`.

What you get:

- Efe (`efe@caldova.com`) is the signed-in user in the header and on anything he drafts.
- The business date is pinned to 5 Jan 2027, 09:00 Toronto. Polling and timers still tick in real time.
- Times display in America/Toronto whatever the laptop's time zone (override with `WAYPOINT_DISPLAY_TIME_ZONE`).
- The seeded history has 24 completed agent runs and cases (the same ids and timestamps after every
  reset). INV-ANN-2610 has not been run yet.
- **Run assurance** on INV-ANN-2610 replays a bounded run of about 16 seconds: pending, then running
  with expert lanes completing, then completed. It writes the case, the recommendation, the expert
  evidence and Efe's Finance draft. Activity shows the run while it plays, and nothing stays running.
- Every citation opens bundled text (MSA, MSA Amendment 2, invoices and PO records) through
  `/api/source-documents`.

## Guard rails

Demo mode is off by default (`APP_DEMO_MODE`). The API logs a loud banner when it is on, and refuses
to start in demo mode if any of these hold:

- any cloud setting is set (database, OneLake, Foundry, OpenAI);
- MSAL or API-key auth is on, or local auth is off;
- a hosted-environment variable is present (`WEBSITE_*`, `CONTAINER_APP_*`, `KUBERNETES_SERVICE_*`,
  `IDENTITY_ENDPOINT`);
- the bind host is not loopback.

The stale-run reaper is disabled only in demo mode.

## Layout

| Path | What it is |
| --- | --- |
| `manifest.json`, `manifest.sha256` | Single source of truth: suppliers, invoices, lines, rates, amounts, dispositions, evidence, documents and the email. |
| `sources/` | Pinned inputs: Efe's Finance workbook (unchanged) and the Foundry pack trace and knowledge at 7553321. |
| `fixtures/expert-evidence-inv-ann-2610.json` | The Foundry trace's `expert_evidence` for INV-ANN-2610, unchanged. |
| `email/efe-email.{json,md}` | Efe's email as a Work IQ-style tool result. It attaches the prototype zip and the workbook. |
| `docs/` | Invoice text, PDFs, PO/operational records and the aligned Amendment 2 that citations resolve to. |
| `generated/demo-state.json` | Seed for demo mode: history runs, cases, recommendations, live execution. |
| `PROVENANCE.md` | A captured, adapted or authored label for every file. |
| `tools/build_bundle.py` | Regenerates everything from `sources/` and the corpus. |

## Rebuild or verify

```pwsh
uv run --project apps/waypoint/api --with openpyxl python demo/annterra/tools/build_bundle.py          # rebuild
uv run --project apps/waypoint/api --with openpyxl python demo/annterra/tools/build_bundle.py --check  # fail on drift
```

Tests: `cd apps/waypoint/api; uv run pytest tests/test_demo_mode.py`.
