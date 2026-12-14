# Waypoint

Caldova's supplier invoice app for finance ops. Created from the Caldova production template.

- `apps/api`: the API (Node, no framework). Reads the system of record, never a spreadsheet.
- `apps/web`: the screens, built with `design-system/`.
- `design-system/`: Caldova tokens and patterns. Use them; don't invent new colours.
- `data/erp-sandbox.json`: sandbox extract for local runs (fictional demo data).
- `prototype/supplier-rate-check`: Efe's original app (`supplier-rate-check-source.zip`), kept for reference while it is converted.
- `inbox/`: Efe's email attachments (his app zip and the Finance workbook).
