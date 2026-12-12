import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";

const DECISIONS = ["approve", "review", "recover", "escalate"] as const;
type Decision = (typeof DECISIONS)[number];

// Upstream agents occasionally emit the noun/past-tense form.
const DECISION_ALIASES: Record<string, Decision> = {
  recovery: "recover",
  approved: "approve",
};

const RUN_STATUSES = [
  "pending",
  "queued",
  "waiting",
  "created",
  "running",
  "in_progress",
  "active",
  "partial",
  "completed",
  "failed",
  "error",
] as const;
type RunStatus = (typeof RUN_STATUSES)[number];

// Proposed next actions the agents emit (snake_case ids, open-ended upstream).
const ACTIONS = [
  "recommend_recover",
  "draft_supplier_dispute",
  "request_legal_escalation",
  "request_quality_review",
  "withhold_disputed_amount",
  "approve_payment",
  "approve_invoice",
  "escalate_legal_ip_review",
  "escalate_quality_release_review",
  "escalate_quality_deviation",
  "escalate_human_review",
  "escalate_high_severity_duplicate_invoice",
  "pay_undisputed_amount_if_other_controls_pass",
  "request_approved_scope_change_acceptance_and_supporting_records",
  "request_supplier_backup_or_credit",
  "request_supplier_credit_or_backup",
  "close_assurance_case",
  "close_no_recovery",
  "record_no_recovery",
  "retain_evidence_gaps_for_audit",
  "retain_evidence_trail",
] as const;
type Action = (typeof ACTIONS)[number];

// Reconciliation categories on invoice decisions and findings.
const CATEGORIES = [
  "api_handling",
  "approved_quality_work",
  "approved_surge_work",
  "batch_reconciliation",
  "contract_rate",
  "duplicate_invoice",
  "duplicate_qa_charge",
  "ip_sensitive_tooling",
  "matched_cleaning",
  "matched_conversion",
  "matched_production",
  "overtime_premium",
  "packaging_changeover",
  "quality_deviation",
  "quality_hold",
  "rate_card_minimum",
  "storage_condition",
  "tech_transfer",
  "unmatched_invoice",
] as const;
type Category = (typeof CATEGORIES)[number];

// Manufacturing scenarios (`scenario_id` without its `wps-` prefix).
const SCENARIOS = [
  "api-handling",
  "approved-surge",
  "contract-rate-change",
  "duplicate-submission",
  "ip-sensitive-work",
  "matched-production",
  "quality-release",
  "storage-condition",
  "surge-capacity",
  "unmatched-invoice",
] as const;
type Scenario = (typeof SCENARIOS)[number];

// Operational evidence record types attached to findings.
const EVIDENCE_TYPES = [
  "batch_plan",
  "batch_profile",
  "batch_record",
  "capacity_agreement",
  "contract",
  "deviation_log",
  "deviation_record",
  "email",
  "invoice_pdf",
  "production_plan",
  "production_schedule",
  "purchase_order",
  "qa_hold_log",
  "qa_protocol",
  "qa_release_log",
  "supplier_submission",
] as const;
type EvidenceType = (typeof EVIDENCE_TYPES)[number];

const DRAFT_TYPES = [
  "supplier_dispute",
  "approval_summary",
  "escalation_packet",
  "finance_review",
] as const;
type DraftType = (typeof DRAFT_TYPES)[number];

// Data classification on evidence items.
const CLASSIFICATIONS = ["standard", "confidential", "ip_sensitive", "supporting", "context"] as const;
type Classification = (typeof CLASSIFICATIONS)[number];

const PLANES = ["foundryiq", "fabriciq", "workiq", "webiq"] as const;
type Plane = (typeof PLANES)[number];

// Keep in sync with `lib/integrations.ts`.
const INTEGRATION_KEYS = ["oracle-erp"] as const;
type IntegrationKey = (typeof INTEGRATION_KEYS)[number];

function includes<T extends string>(list: readonly T[], value: string): value is T {
  return (list as readonly string[]).includes(value);
}

/** Turn an unknown snake_case/kebab-case id into readable text. */
export function humanize(value: string): string {
  const text = value.replace(/[_-]+/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : value;
}

export function normalizeDecision(value: string | null | undefined): string {
  const key = (value ?? "").trim().toLowerCase();
  return DECISION_ALIASES[key] ?? key;
}

export function createLabels(t: TFunction<"common">) {
  return {
    /** Display label for an assurance decision; unknown values are humanized. */
    decision(value: string | null | undefined): string {
      const key = normalizeDecision(value);
      if (key === "unknown") return t("unknown");
      return includes(DECISIONS, key) ? t(`decision.${key}`) : humanize(value ?? "");
    },
    /** Display label for a run status; unknown values are humanized. */
    runStatus(value: string | null | undefined): string {
      const key = (value ?? "").trim().toLowerCase();
      return includes(RUN_STATUSES, key) ? t(`runStatus.${key as RunStatus}`) : humanize(value ?? "");
    },
    /** Display label for a proposed-action id; unknown ids are humanized. */
    action(value: string): string {
      return includes(ACTIONS, value) ? t(`action.${value as Action}`) : humanize(value);
    },
    /** Display label for a reconciliation category; `fallback` formats unknown ids. */
    category(value: string, fallback: (value: string) => string = humanize): string {
      const key = value.trim().toLowerCase().replace(/[\s-]+/g, "_");
      return includes(CATEGORIES, key) ? t(`category.${key as Category}`) : fallback(value);
    },
    /** Display label for a manufacturing scenario, by id (`wps-quality-release`). */
    scenario(id: string | null | undefined, name: string | null | undefined): string {
      const key = (id ?? "").trim().toLowerCase().replace(/^wps-/, "");
      return includes(SCENARIOS, key) ? t(`scenario.${key as Scenario}`) : (name ?? "");
    },
    evidenceType(value: string, fallback: (value: string) => string = humanize): string {
      return includes(EVIDENCE_TYPES, value) ? t(`evidenceType.${value as EvidenceType}`) : fallback(value);
    },
    draftType(value: string, fallback: (value: string) => string = humanize): string {
      return includes(DRAFT_TYPES, value) ? t(`draftType.${value as DraftType}`) : fallback(value);
    },
    classification(value: string): string {
      const key = value.trim().toLowerCase();
      return includes(CLASSIFICATIONS, key) ? t(`classification.${key as Classification}`) : value;
    },
    planeScope(plane: string): string {
      return includes(PLANES, plane) ? t(`planeScope.${plane as Plane}`) : "";
    },
    /** Localized subtitle for a third-party integration; falls back to its English `scope`. */
    integrationScope(integration: { key: string; scope: string }): string {
      return includes(INTEGRATION_KEYS, integration.key)
        ? t(`integrationScope.${integration.key as IntegrationKey}`)
        : integration.scope;
    },
    /** Only a calibrated score is called "confidence". */
    score(ratio: number, calibrated: boolean): string {
      const value = Math.round(ratio * 100);
      return calibrated ? t("score.confidence", { value }) : t("score.evidenceScore", { value });
    },
  };
}

export type Labels = ReturnType<typeof createLabels>;

/** Translated labels for shared domain enums (decisions, run statuses, actions). */
export function useLabels(): Labels {
  const { t } = useTranslation("common");
  return useMemo(() => createLabels(t), [t]);
}
