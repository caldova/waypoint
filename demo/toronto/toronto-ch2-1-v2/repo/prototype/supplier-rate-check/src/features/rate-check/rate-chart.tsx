import type { RateCheckSummary, RateScenario } from "@/domain/rate-check";
import { fmtShort, int, money, usd } from "../format";

const W = 940, H = 520, L = 56, R = 20, T = 28, B = 40;
const Y_MIN = 3.2, Y_MAX = 4.0;
const DAY = 86_400_000;
const t = (d: string) => Date.parse(`${d}T00:00:00Z`);
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);

export function RateChart({ summary, scenario }: { summary: RateCheckSummary; scenario: RateScenario }) {
  const rows = summary.rows;
  if (rows.length === 0) return null;
  // Domain: first day of the first invoice month to the first day after the last invoice month.
  const first = rows[0].invoice.invoiceDay;
  const last = rows[rows.length - 1].invoice.invoiceDay;
  const start = t(`${first.slice(0, 7)}-01`);
  const [ly, lm] = last.slice(0, 7).split("-").map(Number);
  const end = Date.UTC(ly, lm, 1); // first day after the last invoice month
  const x = (ms: number) => L + ((Math.min(Math.max(ms, start), end) - start) / (end - start)) * (W - L - R);
  const y = (p: number) => T + ((Y_MAX - p) / (Y_MAX - Y_MIN)) * (H - T - B);

  const [fy, fm] = first.slice(0, 7).split("-").map(Number);
  const months: number[] = [];
  for (let i = 0; Date.UTC(fy, fm - 1 + i, 1) < end; i++) months.push(Date.UTC(fy, fm - 1 + i, 1));
  const ticks = Array.from({ length: 9 }, (_, i) => Math.round((Y_MIN + i * 0.1) * 100) / 100);

  const eff = scenario.newRate !== undefined && scenario.effectiveDay ? t(scenario.effectiveDay) : undefined;
  const effInRange = eff !== undefined && eff > start && eff < end;
  const stepPath =
    eff !== undefined && scenario.newRate !== undefined
      ? eff <= start
        ? `M${x(start)},${y(scenario.newRate)} H${x(end)}`
        : `M${x(start)},${y(scenario.baseRate)} H${x(eff)} V${y(scenario.newRate)} H${x(end)}`
      : `M${x(start)},${y(scenario.baseRate)} H${x(end)}`;

  const red = rows.filter((r) => r.aboveContract);
  const redXs = red.map((r) => x(t(r.invoice.invoiceDay)));
  const billedRates = new Set(red.map((r) => r.invoice.unitPriceBilled));
  const redLabel =
    billedRates.size === 1 ? `Still billed at ${usd.format([...billedRates][0])}` : "Billed above contract";
  const redTop = red.length ? Math.min(...red.map((r) => y(r.invoice.unitPriceBilled))) : 0;
  const redLow = red.length ? Math.max(...red.map((r) => y(r.contractRate))) : 0;
  const redMid = red.length ? (Math.min(...redXs) + Math.max(...redXs)) / 2 : 0;
  const annotation =
    summary.uniformDiff !== undefined
      ? `${usd.format(summary.uniformDiff)} × ${int.format(summary.overBottles)} bottles = ${money(summary.overbilled)}`
      : `Overbilled total = ${money(summary.overbilled)}`;
  const annW = annotation.length * 8.2 + 28;
  const annX = Math.min(Math.max(redMid - annW / 2, L + 4), W - R - annW);

  const summaryText = red.length
    ? `${red.length} of ${rows.length} invoices billed above the contracted rate. ${annotation}.`
    : `All ${rows.length} invoices billed within the contracted rate.`;

  return (
    <figure className="flex h-full min-h-0 flex-col">
      <figcaption className="flex items-baseline justify-between gap-4">
        <span className="text-base font-semibold">Annterra invoices vs contracted rate</span>
        <span className="text-sm text-muted-foreground">USD per bottle · {fmtShort(iso(start))} – {fmtShort(iso(end - DAY))}</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" className="mt-2 min-h-0 w-full flex-1" role="img" aria-labelledby="rc-title rc-desc">
        <title id="rc-title">Billed rate per invoice against the contracted rate</title>
        <desc id="rc-desc">{summaryText} The invoice grid lists every value.</desc>

        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="stroke-border" strokeWidth={1} />
            <text x={L - 10} y={y(v) + 4} textAnchor="end" className="fill-muted-foreground text-[12px] tabular-nums">
              ${v.toFixed(2)}
            </text>
          </g>
        ))}
        {months.map((m, i) => {
          const next = months[i + 1] ?? end;
          return (
            <text key={m} x={(x(m) + x(next)) / 2} y={H - 14} textAnchor="middle" className="fill-muted-foreground text-[12px]">
              {new Date(m).toLocaleDateString("en-US", { timeZone: "UTC", month: "short" })}
            </text>
          );
        })}

        {red.map((r) => (
          <rect
            key={`gap-${r.invoice.invoiceNumber}`}
            x={x(t(r.invoice.invoiceDay)) - 8}
            y={y(r.invoice.unitPriceBilled)}
            width={16}
            height={y(r.contractRate) - y(r.invoice.unitPriceBilled)}
            rx={3}
            className="fill-red-600/15"
          />
        ))}

        {effInRange ? (
          <g>
            <line x1={x(eff as number)} x2={x(eff as number)} y1={T - 6} y2={H - B} className="stroke-foreground/50" strokeDasharray="5 5" strokeWidth={1.5} />
            <text x={x(eff as number) - 8} y={T + 4} textAnchor="end" className="fill-foreground text-[13px] font-medium">
              New rate effective {fmtShort(scenario.effectiveDay as string)}
            </text>
          </g>
        ) : null}

        <path d={stepPath} fill="none" className="stroke-primary" strokeWidth={3} strokeLinejoin="round" />
        <text x={L + 8} y={y(scenario.baseRate) - 8} className="fill-primary text-[12px] font-medium">
          Contract {usd.format(scenario.baseRate)}
        </text>
        {scenario.newRate !== undefined && eff !== undefined && eff < end ? (
          <text x={x(Math.max(eff, start)) + 10} y={y(scenario.newRate) + 18} textAnchor="start" className="fill-primary text-[12px] font-medium">
            Contract {usd.format(scenario.newRate)}
          </text>
        ) : null}

        {red.length ? (
          <g>
            <path
              d={`M${Math.min(...redXs) - 10},${redTop - 16} v-6 H${Math.max(...redXs) + 10} v6`}
              fill="none"
              className="stroke-red-700"
              strokeWidth={1.5}
            />
            <text x={redMid} y={redTop - 30} textAnchor="middle" className="fill-red-700 text-[13px] font-semibold">
              {redLabel}
            </text>
            <g transform={`translate(${annX},${Math.min(redLow + 34, H - B - 40)})`}>
              <rect width={annW} height={34} rx={6} className="fill-card stroke-red-300" strokeWidth={1} />
              <text x={annW / 2} y={22} textAnchor="middle" className="fill-red-800 text-[14px] font-semibold tabular-nums">
                {annotation}
              </text>
            </g>
          </g>
        ) : null}

        {rows.map((r) => (
          <circle
            key={r.invoice.invoiceNumber}
            cx={x(t(r.invoice.invoiceDay))}
            cy={y(r.invoice.unitPriceBilled)}
            r={7}
            className={r.aboveContract ? "fill-red-600" : "fill-green-600"}
            stroke="white"
            strokeWidth={2}
          />
        ))}
      </svg>
      <div className="mt-2 flex flex-wrap gap-5 text-sm" aria-hidden="true">
        <span className="flex items-center gap-2"><span className="h-[3px] w-5 rounded bg-primary" />Contracted rate</span>
        <span className="flex items-center gap-2"><span className="size-3 rounded-full bg-green-600" />Invoice within contract</span>
        <span className="flex items-center gap-2"><span className="size-3 rounded-full bg-red-600" />Invoice above contract</span>
      </div>
    </figure>
  );
}
