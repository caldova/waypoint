import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCaption, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RateCheckSummary } from "@/domain/rate-check";
import { contracts } from "@/data/contracts";
import { cn } from "@/lib/utils";
import { fmtDay, int, money, usd } from "../format";

export function StatusChip({ above }: { above: boolean }) {
  return above ? (
    <Badge className="border-red-200 bg-red-50 text-red-800">
      <span className="size-1.5 rounded-full bg-red-600" aria-hidden="true" />
      Above contract
    </Badge>
  ) : (
    <Badge className="border-green-200 bg-green-50 text-green-800">
      <span className="size-1.5 rounded-full bg-green-600" aria-hidden="true" />
      Within contract
    </Badge>
  );
}

export function InvoiceGrid({ summary }: { summary: RateCheckSummary }) {
  const pending = contracts.filter((c) => c.status !== "In force");
  return (
    <Table className="text-[13px] [&_td]:py-2.5 [&_th]:h-10">
      <TableCaption className="sr-only">Annterra invoices: billed rate against the contract rate in effect on each invoice date</TableCaption>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead scope="col" className="pl-4">Invoice</TableHead>
          <TableHead scope="col">Date</TableHead>
          <TableHead scope="col" className="text-right">Bottles</TableHead>
          <TableHead scope="col" className="text-right">Billed rate</TableHead>
          <TableHead scope="col" className="text-right">Contract rate</TableHead>
          <TableHead scope="col" className="text-right">Billed total</TableHead>
          <TableHead scope="col" className="text-right">Contract total</TableHead>
          <TableHead scope="col" className="text-right">Over</TableHead>
          <TableHead scope="col" className="pr-4">Status</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {summary.rows.map((r) => (
          <TableRow
            key={r.invoice.invoiceNumber}
            className={cn(r.aboveContract && "bg-red-50/70 shadow-[inset_3px_0_0_var(--color-red-600)] hover:bg-red-50")}
          >
            <TableHead scope="row" className="pl-4 font-medium">{r.invoice.invoiceNumber}</TableHead>
            <TableCell className="whitespace-nowrap">{fmtDay(r.invoice.invoiceDay)}</TableCell>
            <TableCell className="text-right tabular-nums">{int.format(r.invoice.bottles)}</TableCell>
            <TableCell className={cn("text-right tabular-nums", r.aboveContract && "font-semibold text-red-700")}>
              {usd.format(r.invoice.unitPriceBilled)}
            </TableCell>
            <TableCell className="text-right tabular-nums">{usd.format(r.contractRate)}</TableCell>
            <TableCell className="text-right tabular-nums">{money(r.billedTotal)}</TableCell>
            <TableCell className="text-right tabular-nums">{money(r.contractTotal)}</TableCell>
            <TableCell className={cn("text-right tabular-nums", r.aboveContract ? "font-semibold text-red-700" : "text-muted-foreground")}>
              {r.aboveContract ? money(r.over) : "—"}
            </TableCell>
            <TableCell className="pr-4"><StatusChip above={r.aboveContract} /></TableCell>
          </TableRow>
        ))}
        {pending.map((c) => (
          <TableRow key={c.id} className="bg-muted/60 hover:bg-muted/60">
            <TableHead scope="row" colSpan={8} className="pl-4 font-normal text-muted-foreground">
              {c.shortTitle} – First invoice pending
            </TableHead>
            <TableCell className="pr-4">
              <Badge className="border-border bg-background text-muted-foreground">Pending</Badge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
      <TableFooter className="bg-transparent">
        <TableRow className="hover:bg-transparent">
          <TableHead scope="row" colSpan={5} className="pl-4">Total</TableHead>
          <TableCell className="text-right tabular-nums">{money(summary.rows.reduce((s, r) => s + r.billedTotal, 0))}</TableCell>
          <TableCell className="text-right tabular-nums">{money(summary.rows.reduce((s, r) => s + r.contractTotal, 0))}</TableCell>
          <TableCell className="text-right font-semibold tabular-nums text-red-700">{money(summary.overbilled)}</TableCell>
          <TableCell className="pr-4" />
        </TableRow>
      </TableFooter>
    </Table>
  );
}
