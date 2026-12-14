# Annterra bundle provenance

Every file in this bundle carries one of three labels:

| Label | Meaning |
| --- | --- |
| **captured** | Copied byte-for-byte from a real artefact (Efe's workbook, the corpus seed and contracts, the Foundry pack). |
| **adapted** | Shaped after a real artefact (for example, an eval item's agent output), but filled only with facts from this bundle's sources. |
| **authored** | Written for this bundle. The numbers come from captured sources; the prose is new. |

The sources are pinned in `sources/sources.json`. `tools/build_bundle.py --check` fails if any pinned
hash drifts or if a generated file differs from what the sources produce. Text sources are hashed
with LF newlines, so a CRLF checkout produces the same hashes.

## Sources

| File | Label | Origin |
| --- | --- | --- |
| `sources/Annterra invoice export - Finance.xlsx` | captured | Efe's Finance export, copied unchanged (sha256 `b085a605…3da22`). The workbook marks itself as fictional demo data on its Export Info sheet. The manifest's invoice quantities, prices, dates, statuses and PO are cross-checked against it. |
| Efe's prototype zip (`C:\Users\sejuare\Downloads\supplier-rate-check-source 1.zip`) | captured, referenced only | Not copied or modified. The email cites its sha256 and size. |
| `modules/corpus/data/waypoint/waypoint-seed.json` | captured | The corpus seed on this branch. The Waypoint demo store loads this file unchanged. |
| `modules/corpus/data/contracts/source-markdown/sup-016-*.md` | captured | The Annterra MSA and Amendment 2 in the corpus. MSA citations open the corpus file unchanged. Amendment 2 citations open the aligned copy in `docs/contracts/` (see below). |
| `sources/foundry-pack-7553321/trace-839fc4e7….json` | captured from the pack; **hand-authored upstream** | bigfoundry `scenario-api/packs/waypoint/sections/traces.json` at commit 7553321 (branch `sethjuarez/waypoint-annterra-trace`). The pack's own PROVENANCE.md (lines 39-46) says this trace was hand-authored. |
| `sources/foundry-pack-7553321/knowledge/*.md` | captured from the pack; authored upstream | The knowledge documents that the trace's `source_ref`s point at, with their content unchanged. |

## Generated files

| File | Label | Notes |
| --- | --- | --- |
| `manifest.json`, `manifest.sha256` | derived | The single source of truth: suppliers, invoices, lines, rates, amounts, dispositions, evidence, documents and the email. Built from the sources above. |
| `fixtures/expert-evidence-inv-ann-2610.json` | captured (authored upstream) | The trace's `output`, byte-for-byte: 5 claims, all `supports: recover`. Ch2-1 and Ch2-3 show the same evidence. |
| `email/efe-email.{json,md}` | **authored** | Efe's hand-off email. The figures come from the workbook. The recipient (Jess, jess@caldova.com), the send time and the wording are authored. |
| `docs/invoices/*.md`, `docs/invoices/*.pdf` | **authored** | Invoice renderings. The corpus seed points at `html_uri`/`pdf_uri` files that the corpus does not ship. The fields and amounts come from the seed. |
| `docs/contracts/sup-016-annterra-pharma-msa-amendment-2.md` | **adapted** | Corpus Amendment 2 with sections 1-2 renumbered to the Foundry heading "§2 Unit price change" (resolves gap 7). Every sentence is verbatim. The corpus ref, the evidence refs and the Foundry knowledge ref all open this one document, so the case citation and the trace citation agree. |
| `docs/records/*.md` | **authored** | Stand-ins for operational records (PO, receipt, ledger). The excerpt is the seed's evidence text, unchanged. |
| `generated/demo-state.json` | mixed (per-item `provenance`) | The executions that Waypoint's offline mode replays, plus the document allowlist. |

The bundled documents carry no provenance note in their body, because they open on stage. Each document's label (captured, adapted, authored or authored-upstream) is in `manifest.json` under `documents[ref].provenance` and in the table above.

### Inside `generated/demo-state.json`

- **INV-ANN-2610 (the live run)**
  - The `contract-policy-expert` lane is the captured trace output, unchanged.
  - The `operations-data-expert` lane is **authored** from the seed and the workbook.
  - The recommendation (decision and money) comes from the seed finding. Expert evidence and the business decision stay separate: `supports: recover` is evidence, not a disposition.
  - The Finance draft is **authored**.
- **Other Annterra invoices (2606-2609, 2611, 2612)**
  - Both expert lanes are **authored** from the seed, the workbook and the corpus MSA/Amendment 2.
  - Their citations point at the corpus contract sections and the generated invoice documents.
- **Other suppliers' history (18 runs)**
  - These are **adapted**: they follow the output shape of the contract-policy eval items (CPA1-Fxxx-INVyyy, real past agent outputs).
  - Every claim is drawn from the seed finding and evidence for that invoice. No claim about any other supplier is carried over.
- **Run timestamps** are **authored**. They are relative to a pinned business date of 2027-01-05 14:00 UTC (America/Toronto), so history lines up with the invoice dates.

## Known gaps between the sources

None of these gaps is numeric. The workbook, the corpus seed, the stage script and the trace agree on 40,000 / 42,000 / 38,000 bottles, $3.85 billed vs $3.40 contracted from 2026-10-01, and $18,000 / $18,900 / $17,100 (total $54,000 = $36,900 recover + $17,100 review).

1. The prototype zip does not contain the xlsx; the workbook comes from the Waypoint Project's rehearsal files.
2. The workbook has no volume-cap field. The 46,000 bottles/month cap appears in Efe's prototype (`contracts.ts`) and in corpus MSA §2.
3. The stage script writes "Received - pending approval" with a hyphen; the workbook uses an en dash ("Received – pending approval").
4. The trace's line id is `INV-ANN-2610-L001`; the corpus seed uses `INV-ANN-2610-L1`.
5. The rehearsal figure of $61,110 is superseded by $54,000.
6. The corpus seed's invoice `html_uri`/`pdf_uri` point at files that don't exist, so the bundle generates authored renderings for them.
7. The Foundry knowledge doc calls Amendment 2 "§2 Unit price change". In the corpus amendment, §1 is "Rate change" and §2 is "Effective date". The quoted text matches, and both documents say the amendment was signed on 18 Sep 2026. **Resolved in the bundle:** `docs/contracts/` carries an adapted Amendment 2 that uses the Foundry heading (§1 Amended schedule, §2 Unit price change, then §3-§5 as in the corpus). The corpus file is unchanged because other modules share it.
