// Pure rate-check logic. No React, no connectors: unit-testable and reusable.
import type { Invoice } from "@/data/invoices-excel";
import type { Contract } from "@/data/contracts";

export interface RateScenario {
  baseRate: number;
  newRate?: number;
  effectiveDay?: string; // YYYY-MM-DD; invoices dated on/after use newRate
}

export interface CheckedInvoice {
  invoice: Invoice;
  contractRate: number;
  billedTotal: number;
  contractTotal: number;
  over: number; // (billed rate − contract rate) × bottles, never below 0
  aboveContract: boolean;
}

export interface RateCheckSummary {
  rows: CheckedInvoice[];
  overbilled: number;
  overBottles: number;
  overInvoices: number;
  /** Set when every overbilled invoice has the same per-bottle difference. */
  uniformDiff?: number;
  currentContractRate: number;
  currentBilledRate?: number;
}

export const cents = (n: number) => Math.round(n * 100) / 100;

export function scenarioFor(contract: Contract, effectiveDay?: string): RateScenario | undefined {
  if (!contract.rate) return undefined;
  return {
    baseRate: contract.rate.baseRate,
    newRate: contract.rate.newRate,
    effectiveDay: contract.rate.newRate !== undefined ? effectiveDay ?? contract.rate.defaultEffectiveDay : undefined,
  };
}

/** Contract rate for an invoice date: base rate before the effective date, new rate on or after it. */
export function contractRateOn(day: string, s: RateScenario): number {
  if (s.newRate !== undefined && s.effectiveDay !== undefined && day >= s.effectiveDay) return s.newRate;
  return s.baseRate;
}

export function checkInvoices(invoices: Invoice[], s: RateScenario): RateCheckSummary {
  const rows = [...invoices]
    .sort((a, b) => a.invoiceDay.localeCompare(b.invoiceDay))
    .map((invoice): CheckedInvoice => {
      const contractRate = contractRateOn(invoice.invoiceDay, s);
      const diff = cents(invoice.unitPriceBilled - contractRate);
      return {
        invoice,
        contractRate,
        billedTotal: invoice.lineTotal,
        contractTotal: cents(contractRate * invoice.bottles),
        over: diff > 0 ? cents(diff * invoice.bottles) : 0,
        aboveContract: diff > 0,
      };
    });
  const flagged = rows.filter((r) => r.aboveContract);
  const diffs = new Set(flagged.map((r) => cents(r.invoice.unitPriceBilled - r.contractRate)));
  const latest = rows[rows.length - 1];
  return {
    rows,
    overbilled: cents(flagged.reduce((t, r) => t + r.over, 0)),
    overBottles: flagged.reduce((t, r) => t + r.invoice.bottles, 0),
    overInvoices: flagged.length,
    uniformDiff: diffs.size === 1 ? [...diffs][0] : undefined,
    currentContractRate: latest ? latest.contractRate : s.newRate ?? s.baseRate,
    currentBilledRate: latest?.invoice.unitPriceBilled,
  };
}
