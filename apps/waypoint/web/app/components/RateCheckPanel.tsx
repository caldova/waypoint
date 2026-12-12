import { useId } from "react";
import { useTranslation } from "react-i18next";
import { useFormat, type Formatters } from "../i18n/format";

export interface RateCheckRow {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  quantity: string | number;
  billed_rate: string | number;
  contract_rate: string | number;
  rate_difference: string | number;
  overbilled_amount: string | number;
  above_contract: boolean;
  payment_status: string | null;
}

export interface RateCheckSummary {
  overbilled_amount: string | number;
  overbilled_invoice_count: number;
  overbilled_quantity: string | number;
  uniform_rate_difference: string | number | null;
  current_contract_rate: string | number;
  current_billed_rate: string | number;
  latest_invoice_number: string;
  first_invoice_date: string;
  latest_invoice_date: string;
}

export interface RateCheck {
  invoice_id: string;
  applicable: boolean;
  supplier_name: string | null;
  supplier_display_id: string | null;
  sku: string | null;
  product: string | null;
  unit: string | null;
  currency: string;
  base_rate: string | number | null;
  new_rate: string | number | null;
  effective_date: string | null;
  contract_title: string | null;
  rows: RateCheckRow[];
  summary: RateCheckSummary | null;
}

const UTC = { timeZone: "UTC" } as const;
const DAY_MS = 86_400_000;

/** Rate-check dates are calendar days; read them at UTC midnight so Oct 1 never renders as Sep 30. */
function dayMs(day: string): number {
  return Date.parse(`${day.slice(0, 10)}T00:00:00Z`);
}

function num(value: string | number | null | undefined): number {
  const amount = typeof value === "number" ? value : Number(value ?? 0);
  return Number.isFinite(amount) ? amount : 0;
}

function rate(fmt: Formatters, value: string | number | null | undefined, currency: string) {
  return fmt.currency(value, currency, {
    unitPrice: true,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function wholeMoney(fmt: Formatters, value: string | number, currency: string) {
  const amount = num(value);
  return Number.isInteger(amount)
    ? fmt.currency(amount, currency, { minimumFractionDigits: 0, maximumFractionDigits: 0 })
    : fmt.currency(amount, currency);
}

/**
 * Contracted unit rate against what the supplier billed, across the supplier's invoices for
 * this SKU. Mirrors the Supplier Rate Check prototype: three tiles and a step chart.
 */
export function RateCheckPanel({ check }: { check: RateCheck }) {
  const { t } = useTranslation("invoices");
  const fmt = useFormat();
  const summary = check.summary;
  if (!check.applicable || !summary || check.rows.length === 0) {
    return null;
  }

  const currency = check.currency || "USD";
  const unit = t(`rateCheck.units.${check.unit ?? "unit"}`, {
    defaultValue: check.unit ?? t("rateCheck.units.unit"),
  });
  const unitPlural = t(`rateCheck.unitsPlural.${check.unit ?? "unit"}`, {
    defaultValue: unit,
  });
  const effective = check.effective_date;
  const effectiveLong = effective ? fmt.date(dayMs(effective), { ...UTC, dateStyle: "medium" }) : null;
  const effectiveShort = effective
    ? fmt.date(dayMs(effective), { ...UTC, month: "short", day: "numeric" })
    : null;
  const overbilled = num(summary.overbilled_amount) > 0;

  const tiles = [
    {
      key: "contracted",
      label: t("rateCheck.contractedRate"),
      value: rate(fmt, summary.current_contract_rate, currency),
      detail: effectiveLong
        ? t("rateCheck.perUnitFrom", { unit, date: effectiveLong })
        : t("rateCheck.perUnit", { unit }),
      tone: "text-slate-950",
    },
    {
      key: "billed",
      label: t("rateCheck.billedRate"),
      value: rate(fmt, summary.current_billed_rate, currency),
      detail: t("rateCheck.perUnitLatest", { unit, invoice: summary.latest_invoice_number }),
      tone:
        num(summary.current_billed_rate) > num(summary.current_contract_rate)
          ? "text-red-700"
          : "text-slate-950",
    },
    {
      key: "overbilled",
      label: effectiveShort
        ? t("rateCheck.overbilledSince", { date: effectiveShort })
        : t("rateCheck.overbilled"),
      value: wholeMoney(fmt, summary.overbilled_amount, currency),
      detail: t("rateCheck.invoicesAndUnits", {
        count: summary.overbilled_invoice_count,
        quantity: fmt.number(summary.overbilled_quantity),
        units: unitPlural,
      }),
      tone: overbilled ? "text-red-700" : "text-emerald-700",
    },
  ];

  return (
    <section
      aria-labelledby="rate-check-title"
      className="border-b border-slate-200 px-5 py-5"
      data-testid="rate-check-panel"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h3 id="rate-check-title" className="text-base font-semibold text-slate-950">
          {t("rateCheck.title")}
        </h3>
        {check.sku ? <span className="shrink-0 font-mono text-xs text-slate-600">{check.sku}</span> : null}
      </div>
      {check.product ? <p className="mt-0.5 text-xs text-slate-600">{check.product}</p> : null}
      <dl className="mt-3 grid grid-cols-3 gap-2">
        {tiles.map((tile) => (
          <div key={tile.key} className="min-w-0 rounded-md border border-slate-200 bg-white px-3 py-2.5">
            <dt className="text-xs font-medium text-slate-600">{tile.label}</dt>
            <dd className={`mt-1 text-xl font-semibold tabular-nums tracking-tight ${tile.tone}`}>
              {tile.value}
            </dd>
            <dd className="mt-0.5 text-xs leading-snug text-slate-600">{tile.detail}</dd>
          </div>
        ))}
      </dl>
      <RateStepChart check={check} summary={summary} unit={unit} unitPlural={unitPlural} effectiveShort={effectiveShort} />
      {check.contract_title ? (
        <p className="mt-2 text-xs text-slate-600">
          {t("rateCheck.basis", { contract: check.contract_title })}
        </p>
      ) : null}
    </section>
  );
}

const W = 470;
const H = 250;
const L = 44;
const R = 10;
const T = 26;
const B = 26;

function RateStepChart({
  check,
  summary,
  unit,
  unitPlural,
  effectiveShort,
}: {
  check: RateCheck;
  summary: RateCheckSummary;
  unit: string;
  unitPlural: string;
  effectiveShort: string | null;
}) {
  const { t } = useTranslation("invoices");
  const fmt = useFormat();
  const ids = useId();
  const currency = check.currency || "USD";
  const rows = check.rows;
  const baseRate = num(check.base_rate);
  const newRate = check.new_rate === null ? null : num(check.new_rate);

  const rates = rows.flatMap((row) => [num(row.billed_rate), num(row.contract_rate)]);
  const yMin = Math.floor((Math.min(...rates) - 0.2) * 10) / 10;
  const yMax = Math.ceil((Math.max(...rates) + 0.15) * 10) / 10;
  const tickCount = Math.round((yMax - yMin) / 0.2);
  const ticks = Array.from({ length: tickCount + 1 }, (_, i) => Math.round((yMin + i * 0.2) * 100) / 100);

  const first = rows[0].invoice_date.slice(0, 7);
  const last = rows[rows.length - 1].invoice_date.slice(0, 7);
  const [fy, fm] = first.split("-").map(Number);
  const [ly, lm] = last.split("-").map(Number);
  const start = Date.UTC(fy, fm - 1, 1);
  const end = Date.UTC(ly, lm, 1);
  const x = (ms: number) => L + ((Math.min(Math.max(ms, start), end) - start) / (end - start)) * (W - L - R);
  const y = (price: number) => T + ((yMax - price) / (yMax - yMin)) * (H - T - B);
  const months: number[] = [];
  for (let i = 0; Date.UTC(fy, fm - 1 + i, 1) < end; i++) {
    months.push(Date.UTC(fy, fm - 1 + i, 1));
  }

  const eff = check.effective_date && newRate !== null ? dayMs(check.effective_date) : null;
  const effInRange = eff !== null && eff > start && eff < end;
  const stepPath =
    eff !== null && newRate !== null
      ? eff <= start
        ? `M${x(start)},${y(newRate)} H${x(end)}`
        : `M${x(start)},${y(baseRate)} H${x(eff)} V${y(newRate)} H${x(end)}`
      : `M${x(start)},${y(baseRate)} H${x(end)}`;

  const red = rows.filter((row) => row.above_contract);
  const redXs = red.map((row) => x(dayMs(row.invoice_date)));
  const billedRates = new Set(red.map((row) => num(row.billed_rate)));
  const redLabel =
    billedRates.size === 1
      ? t("rateCheck.chart.stillBilled", { rate: rate(fmt, [...billedRates][0], currency) })
      : t("rateCheck.chart.billedAbove");
  const redTop = red.length ? Math.min(...red.map((row) => y(num(row.billed_rate)))) : 0;
  const redLow = red.length ? Math.max(...red.map((row) => y(num(row.contract_rate)))) : 0;
  const redMid = red.length ? (Math.min(...redXs) + Math.max(...redXs)) / 2 : 0;
  const total = fmt.currency(summary.overbilled_amount, currency, {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  });
  const annotation =
    summary.uniform_rate_difference !== null
      ? t("rateCheck.chart.annotation", {
          difference: rate(fmt, summary.uniform_rate_difference, currency),
          quantity: fmt.number(summary.overbilled_quantity),
          units: unitPlural,
          total,
        })
      : t("rateCheck.chart.annotationTotal", { total });
  const annW = Math.min(annotation.length * 6.4 + 20, W - L - R);
  const annX = Math.min(Math.max(redMid - annW / 2, L + 4), W - R - annW);
  const annY = Math.min(redLow + 22, H - B - 28);

  const monthLabel = (ms: number) => fmt.date(ms, { ...UTC, month: "short" }) ?? "";
  const range = `${fmt.date(start, { ...UTC, month: "short" })} – ${fmt.date(end - DAY_MS, { ...UTC, month: "short", year: "numeric" })}`;
  const description = red.length
    ? t("rateCheck.chart.descAbove", { count: red.length, total: rows.length, annotation })
    : t("rateCheck.chart.descWithin", { total: rows.length });

  return (
    <figure className="mt-4">
      <figcaption className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-semibold text-slate-900">
          {t("rateCheck.chart.caption", { supplier: check.supplier_name ?? "" })}
        </span>
        <span className="shrink-0 text-xs text-slate-600">
          {t("rateCheck.chart.range", { currency, unit, range })}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="mt-1 w-full"
        role="img"
        aria-labelledby={`${ids}-title ${ids}-desc`}
      >
        <title id={`${ids}-title`}>{t("rateCheck.chart.title")}</title>
        <desc id={`${ids}-desc`}>{description}</desc>

        {ticks.map((value) => (
          <g key={value}>
            <line x1={L} x2={W - R} y1={y(value)} y2={y(value)} className="stroke-slate-200" strokeWidth={1} />
            <text x={L - 6} y={y(value) + 3.5} textAnchor="end" className="fill-slate-500 text-[10px] tabular-nums">
              {rate(fmt, value, currency)}
            </text>
          </g>
        ))}
        {months.map((month, i) => (
          <text
            key={month}
            x={(x(month) + x(months[i + 1] ?? end)) / 2}
            y={H - 8}
            textAnchor="middle"
            className="fill-slate-500 text-[10px]"
          >
            {monthLabel(month)}
          </text>
        ))}

        {red.map((row) => (
          <rect
            key={`gap-${row.invoice_number}`}
            x={x(dayMs(row.invoice_date)) - 6}
            y={y(num(row.billed_rate))}
            width={12}
            height={y(num(row.contract_rate)) - y(num(row.billed_rate))}
            rx={2}
            className="fill-red-600/15"
          />
        ))}

        {effInRange && effectiveShort ? (
          <g>
            <line
              x1={x(eff)}
              x2={x(eff)}
              y1={T - 8}
              y2={H - B}
              className="stroke-slate-500"
              strokeDasharray="4 4"
              strokeWidth={1.25}
            />
            <text x={x(eff) - 6} y={T - 12} textAnchor="end" className="fill-slate-700 text-[10.5px] font-medium">
              {t("rateCheck.chart.effective", { date: effectiveShort })}
            </text>
          </g>
        ) : null}

        <path d={stepPath} fill="none" className="stroke-blue-600" strokeWidth={2.5} strokeLinejoin="round" />
        <text x={L + 6} y={y(baseRate) - 6} className="fill-blue-700 text-[10px] font-medium">
          {t("rateCheck.chart.contract", { rate: rate(fmt, baseRate, currency) })}
        </text>
        {newRate !== null && eff !== null && eff < end ? (
          <text x={x(Math.max(eff, start)) + 6} y={y(newRate) + 14} className="fill-blue-700 text-[10px] font-medium">
            {t("rateCheck.chart.contract", { rate: rate(fmt, newRate, currency) })}
          </text>
        ) : null}

        {red.length ? (
          <g>
            <path
              d={`M${Math.min(...redXs) - 8},${redTop - 11} v-4 H${Math.max(...redXs) + 8} v4`}
              fill="none"
              className="stroke-red-700"
              strokeWidth={1.25}
            />
            <text x={redMid} y={redTop - 20} textAnchor="middle" className="fill-red-700 text-[10.5px] font-semibold">
              {redLabel}
            </text>
            <g transform={`translate(${annX},${annY})`}>
              <rect width={annW} height={22} rx={4} className="fill-white stroke-red-300" strokeWidth={1} />
              <text x={annW / 2} y={14.5} textAnchor="middle" className="fill-red-800 text-[10.5px] font-semibold tabular-nums">
                {annotation}
              </text>
            </g>
          </g>
        ) : null}

        {rows.map((row) => (
          <circle
            key={row.invoice_number}
            cx={x(dayMs(row.invoice_date))}
            cy={y(num(row.billed_rate))}
            r={5}
            className={row.above_contract ? "fill-red-600" : "fill-emerald-600"}
            stroke="white"
            strokeWidth={1.5}
          >
            <title>
              {`${row.invoice_number} · ${rate(fmt, row.billed_rate, currency)}`}
            </title>
          </circle>
        ))}
      </svg>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600" aria-hidden="true">
        <span className="flex items-center gap-1.5">
          <span className="h-[3px] w-4 rounded bg-blue-600" />
          {t("rateCheck.chart.legendContract")}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-emerald-600" />
          {t("rateCheck.chart.legendWithin")}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-red-600" />
          {t("rateCheck.chart.legendAbove")}
        </span>
      </div>
    </figure>
  );
}
