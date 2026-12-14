// "Share with Finance": builds an email listing the flagged invoices and saves it
// to the signed-in user's Outlook Drafts. It NEVER sends: only DraftEmail is called.
import { Office365OutlookService } from "../../generated";
import { financeRecipient, supplier, type Contract } from "@/data/contracts";
import type { RateCheckSummary } from "@/domain/rate-check";
import { logConnectorFailure } from "@/lib/connector-safety";

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const int = new Intl.NumberFormat("en-US");

function esc(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function day(d: string): string {
  return new Date(d).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
}

export interface FinanceDraft {
  to: string;
  subject: string;
  html: string;
}

export function buildFinanceDraft(summary: RateCheckSummary, contract: Contract, effectiveDay?: string): FinanceDraft {
  const flagged = summary.rows.filter((r) => r.aboveContract);
  const cell = 'style="border:1px solid #d0d5dd;padding:4px 8px"';
  const num = 'style="border:1px solid #d0d5dd;padding:4px 8px;text-align:right"';
  const rows = flagged
    .map(
      (r) =>
        `<tr><td ${cell}>${esc(r.invoice.invoiceNumber)}</td><td ${cell}>${day(r.invoice.invoiceDay)}</td>` +
        `<td ${num}>${int.format(r.invoice.bottles)}</td><td ${num}>${usd.format(r.invoice.unitPriceBilled)}</td>` +
        `<td ${num}>${usd.format(r.contractRate)}</td><td ${num}><b>${usd.format(r.over)}</b></td>` +
        `<td ${cell}>${esc(r.invoice.status)}</td></tr>`,
    )
    .join("");
  const basis =
    effectiveDay && contract.rate?.newRate !== undefined
      ? `${esc(contract.title)} sets the rate at ${usd.format(contract.rate.newRate)} per bottle from ${day(effectiveDay)}.`
      : `${esc(contract.title)} sets the rate at ${usd.format(contract.rate?.baseRate ?? 0)} per bottle.`;
  const html =
    `<p>Hi ${esc(financeRecipient.name.split(" ")[0])},</p>` +
    `<p>${basis} ${supplier.name} has billed the invoices below above that rate, ` +
    `a total of <b>${usd.format(summary.overbilled)}</b>.</p>` +
    (flagged.length
      ? `<table style="border-collapse:collapse;font-family:Segoe UI,Arial,sans-serif;font-size:13px">` +
        `<tr><th ${cell}>Invoice</th><th ${cell}>Date</th><th ${cell}>Bottles</th><th ${cell}>Billed rate</th>` +
        `<th ${cell}>Contract rate</th><th ${cell}>Over</th><th ${cell}>Payment status</th></tr>${rows}</table>`
      : `<p>No invoices are above the contract rate.</p>`) +
    `<p>Under MSA cl. 5.4, overbilled amounts are credited within 30 days of written notice, and disputed amounts may be withheld pending resolution.</p>` +
    `<p>Could you review before we raise it with ${supplier.name}?</p><p>Thanks,<br/>Efe</p>`;
  return {
    to: financeRecipient.email,
    subject: `${supplier.name}: ${flagged.length} invoice${flagged.length === 1 ? "" : "s"} billed above contract rate (${usd.format(summary.overbilled)})`,
    html,
  };
}

/** Saves the draft and reads it back. Returns the draft's message id. Never sends. */
export async function saveFinanceDraft(draft: FinanceDraft): Promise<{ id: string; confirmed: boolean }> {
  const result = await Office365OutlookService.DraftEmail({ To: draft.to, Subject: draft.subject, Body: draft.html });
  if (!result.success) {
    logConnectorFailure("Office365OutlookService.DraftEmail", "action", result.error);
    throw result.error;
  }
  const id = result.data?.Id;
  if (typeof id !== "string" || id.trim() === "") throw new Error("Draft was not confirmed.");
  const check = await Office365OutlookService.GetEmail(id);
  if (!check.success) {
    logConnectorFailure("Office365OutlookService.GetEmail", "action", check.error);
    return { id, confirmed: false };
  }
  const subject = (check.data as { Subject?: unknown } | undefined)?.Subject;
  if (subject !== draft.subject) throw new Error("Saved draft did not match.");
  return { id, confirmed: true };
}
