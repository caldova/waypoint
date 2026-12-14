import type { RateCheckSummary, RateScenario } from "@/domain/rate-check";
import { cn } from "@/lib/utils";
import { fmtDay, fmtShort, int, money, usd } from "../format";

export function KpiTiles({ summary, scenario }: { summary: RateCheckSummary; scenario: RateScenario }) {
  const latest = summary.rows[summary.rows.length - 1];
  const hasNewRate = scenario.newRate !== undefined && scenario.effectiveDay !== undefined;
  return (
    <section aria-label="Key figures" className="grid grid-cols-3 gap-4">
      <Tile
        label="Contracted rate"
        value={usd.format(summary.currentContractRate)}
        note={hasNewRate ? `Per bottle, from ${fmtDay(scenario.effectiveDay as string)}` : "Per bottle"}
      />
      <Tile
        label="Billed rate"
        value={summary.currentBilledRate !== undefined ? usd.format(summary.currentBilledRate) : "—"}
        note={latest ? `Per bottle, latest invoice ${latest.invoice.invoiceNumber}` : "No invoices"}
        alert={summary.currentBilledRate !== undefined && summary.currentBilledRate > summary.currentContractRate}
      />
      <Tile
        label={hasNewRate ? `Overbilled since ${fmtShort(scenario.effectiveDay as string)}` : "Overbilled"}
        value={money(summary.overbilled)}
        note={`${summary.overInvoices} invoice${summary.overInvoices === 1 ? "" : "s"} · ${int.format(summary.overBottles)} bottles`}
        alert={summary.overbilled > 0}
        emphasis
      />
    </section>
  );
}

function Tile({ label, value, note, alert, emphasis }: { label: string; value: string; note: string; alert?: boolean; emphasis?: boolean }) {
  return (
    <div
      className={cn(
        "rounded-lg border bg-card px-5 py-4 shadow-xs",
        emphasis && alert && "border-red-200 bg-red-50",
      )}
    >
      <p className="text-sm font-medium text-muted-foreground">{label}</p>
      <p className={cn("mt-1 text-[2rem] leading-tight font-semibold tabular-nums tracking-tight", alert && "text-red-700")}>
        {value}
      </p>
      <p className="mt-0.5 text-sm text-muted-foreground">{note}</p>
    </div>
  );
}
