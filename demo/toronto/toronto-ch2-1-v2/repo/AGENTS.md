# AGENTS.md

Instructions for agents working in this repo (Caldova production template).

## Rules

1. **System of record.** Invoices, suppliers and contracts live in Postgres behind the Waypoint API (`apps/api`), the same API the agents use. No spreadsheets, no copies in the browser.
2. **Design system.** Screens use `design-system/tokens.css` and the patterns in `design-system/README.md`: white header with the Caldova mark, slate surfaces, royal blue for actions, cards with a 1px slate border, sentence-case labels.
3. **Sign-in.** Every route sits behind Caldova sign-in (Entra ID). Never ship a screen without it.
4. **Tests.** Business rules live in `apps/api` and have `node --test` tests with expected values from the business owner, not from the code.
5. **Cases, not email.** Anything that needs Finance to act becomes a case in the finance queue.
6. **PRs.** One PR per issue, linked in the body, ready for review.

## Run

    node apps/api/server.mjs --port 4180
