# Swapping in the real asset

The pack pins two repo files by sha256 in `pack.json` `assetPins`:
`repo/data/erp-sandbox.json` (Efe's Annterra data) and `repo/AGENTS.md` (the
production template's rules). The recorded run depends on them: the #14
session's server reads the data, the drill reads Efe's numbers off the canvas
with OCR, and the rules quote them. A changed file is a deliberate re-record;
`validate` refuses a file that doesn't match its pin (DP029).

Every repo file is generated: edit `gen/data.ts` (data), `gen/app.ts` (the
rebuilt screen), `gen/server.ts` (the API the session writes) or `gen/repo.ts`
(template, prototype, AGENTS.md), never `repo/` by hand.

1. **Change the source** in `gen/*.ts`. The canonical numbers are Efe's:
   Annterra Pharma Ltd (SUP-0417), Tralvexa 20 mg (TRX-20-30), MSA Amendment 2
   $3.85 -> $3.40 from 1 Oct 2026, invoices INV-ANN-2606..2612 on
   PO-CAL-24-1183, result $3.40 / $3.85 / $54,000 (3 invoices, 120,000
   bottles).
2. **Regenerate.** From the pack folder: `bun gen/repo.ts; bun gen/rules.ts; bun gen/beats.ts`.
3. **See the stale pin.** `demo-pack.cmd validate <pack>` names the file.
4. **Update what quotes it** (only what changed): the `gate(...)` texts and
   summary lines in `gen/rules.ts` (`Above contract`, `Overbilled since Oct 1`,
   the final table) and the OCR waits in beat 4 of `gen/beats.ts`
   (`Annterra Pharma Ltd`, `Above contract`, `$3.40`, `$3.85`, `$54,000`).
5. **Re-pin.** `demo-pack.cmd pin-asset <pack>`; `validate` is clean again.
6. **Drill, then check** with `--monitor "1920x1080@-1920,604"` on an unlocked
   PC (a locked PC makes every OCR crop black). Look at `screen-*.png` in the
   run folder: the maximized canvas with Annterra and the three numbers.

Also keep the GitHub ledger
(`..\github-fixtures\toronto-ch2-1\ledger.json`, PR #7 and issue #14) in step
with any number that changes.