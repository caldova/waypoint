import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useFormat } from "./format";
import { useLabels } from "./labels";

interface RunSummaryFields {
  decision?: string;
  invoice_number?: string;
  invoice_id?: string;
  money_at_risk?: number;
  finding_count?: number;
}

const ASSURANCE_RUN_NAME = /^assurance:\s*(.+)$/i;

/**
 * Run titles and summary lines in the UI language. Runs store English text
 * ("assurance:INV-1", "RECOVER INV-1: $6,100.00 at risk across 1 finding; 3
 * experts consulted."), so both are rebuilt from the run's fields. Callers pass
 * the expert count they show elsewhere on the page so the two never disagree.
 * Runs without the fields keep their stored text.
 */
export function useRunText() {
  const { t } = useTranslation("common");
  const labels = useLabels();
  const fmt = useFormat();

  const title = useCallback(
    (name: string) => {
      const match = ASSURANCE_RUN_NAME.exec(name.trim());
      return match ? t("runSummary.title", { invoice: match[1] }) : name;
    },
    [t],
  );

  const summary = useCallback(
    (stored: string | null | undefined, meta: RunSummaryFields | null | undefined, experts: number) => {
      const invoice = meta?.invoice_number || meta?.invoice_id;
      if (
        !meta?.decision ||
        !invoice ||
        typeof meta.money_at_risk !== "number" ||
        typeof meta.finding_count !== "number" ||
        experts <= 0
      ) {
        return stored ?? "";
      }
      return t("runSummary.line", {
        decision: labels.decision(meta.decision).toLocaleUpperCase(fmt.intlLocale),
        invoice,
        amount: fmt.currency(meta.money_at_risk, "USD", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
        findings: t("runSummary.findings", { count: meta.finding_count }),
        experts: t("runSummary.experts", { count: experts }),
      });
    },
    [t, labels, fmt],
  );

  return { title, summary };
}
