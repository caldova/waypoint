# Rebuilt-screen contract (what the recording depends on)

Beat 4 runs the converted app in the browser canvas and reads it with OCR. The
pack generates that app (`gen/app.ts`, `gen/server.ts`); the #14 session
writes it to `apps/api/server.mjs` and starts it on `127.0.0.1:4180`. Any
replacement (for example the real Waypoint rate-check panel) must keep these
rules.

## 1. Offline and self-contained

- One Node file, no dependencies, no build step. It serves the screen, the
  design tokens (`/design-system/tokens.css`) and its API from the repo.
- No CDN, fonts, analytics or auth calls. The demo runs with the network off.
- Data comes only from `data/erp-sandbox.json` (pinned):

| Route | Returns |
| --- | --- |
| `/api/suppliers` | suppliers |
| `/api/invoices` | invoices |
| `/api/rate-check` | the rate check for every supplier |
| `/api/rate-check/{supplierId}` | the rate check for one supplier (`SUP-0417`) |

## 2. Deterministic render

- No `Date.now()`, `Math.random()`, relative times or locale-dependent
  formats. Money is `en-US`, 2 decimals for rates, whole dollars for totals.
- Invoices sorted newest first. No animations on load or navigation.
- Render every view from memory after the first load; the agent reads the page
  about two seconds after opening it.

## 3. Stable targets

- Clicks are accessibility refs in DOM order; the replay clicks `e3` to open
  Annterra from the queue. Keep link order fixed.
- OCR must find, at 14 px or more on a plain background, in the maximized
  canvas: `Annterra Pharma Ltd`, `Above contract`, `$3.40`, `$3.85`, `$54,000`
  and Efe's labels `Contracted rate`, `Billed rate`, `Overbilled since Oct 1`.

## 4. Look

Waypoint's design (Caldova header, slate cards, the rate chart, the invoice
table), not Efe's shadcn page. Style reference:
`caldova_waypoint/apps/waypoint/web`.

## 5. Freeze

After a recording the data and AGENTS.md are frozen by pin. A change is a
re-record: see `SWAP.md`.