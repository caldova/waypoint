import { useMemo } from "react";
import { useLocale } from "./LocaleProvider";
import type { Locale } from "./config";

/**
 * Regional formatting conventions for each UI language. Spanish uses Latin
 * American conventions (es-419): period decimals, comma grouping, 12-hour time.
 * Traditional Chinese uses Taiwan's (zh-TW); see `TAIWAN_STYLE`.
 */
export const INTL_LOCALES: Record<Locale, string> = {
  en: "en-US",
  es: "es-419",
  "zh-TW": "zh-TW",
};

/**
 * Locales that show every date as `2026/11/05`, every time on a 24-hour clock
 * without seconds (`06:50`), whole currency amounts without cents
 * (`US$111,000`), and a space before compact units (`1 萬`). Taiwan reviewers read 上午12:07 as noon, a bare `$` as New
 * Taiwan dollars, and mixed date styles as different kinds of dates.
 */
const TAIWAN_STYLE: ReadonlySet<Locale> = new Set(["zh-TW"]);

const NUMERIC_DATE: Intl.DateTimeFormatOptions = { year: "numeric", month: "2-digit", day: "2-digit" };
const NUMERIC_TIME: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };

/** Keep which fields the caller asked for, but in the numeric 24-hour style. */
function numericDateOptions(options: Intl.DateTimeFormatOptions): Intl.DateTimeFormatOptions {
  const { dateStyle, timeStyle, timeZone } = options;
  const hasDate = Boolean(dateStyle || options.day || options.weekday);
  const hasTime = Boolean(timeStyle || options.hour || options.minute);
  if (!hasDate && !hasTime) {
    // Month or year labels such as 2026年11月 keep the caller's style.
    return options;
  }
  return {
    ...(hasDate ? NUMERIC_DATE : {}),
    ...(hasTime ? NUMERIC_TIME : {}),
    ...(timeZone ? { timeZone } : {}),
  };
}

type DateInput = string | number | Date | null | undefined;

function toDate(value: DateInput): Date | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function toNumber(value: number | string | null | undefined): number | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const amount = typeof value === "number" ? value : Number(value);
  return Number.isFinite(amount) ? amount : null;
}

export type CurrencyOptions = Pick<Intl.NumberFormatOptions, "minimumFractionDigits" | "maximumFractionDigits"> & {
  unitPrice?: boolean;
};

export interface Formatters {
  locale: Locale;
  /** BCP 47 tag passed to `Intl`. */
  intlLocale: string;
  number(value: number | string | null | undefined, options?: Intl.NumberFormatOptions): string;
  /**
   * Format an amount in its own currency (never converted). Non-numeric input
   * renders as 0. In `TAIWAN_STYLE` locales whole amounts drop their cents
   * unless `unitPrice` is set (e.g. a per-million-token rate).
   */
  currency(value: number | string | null | undefined, currency?: string, options?: CurrencyOptions): string;
  /** Format a 0–1 ratio as a percentage. */
  percent(ratio: number, fractionDigits?: number): string;
  /** Localized date, or `null` when the input isn't a valid date. */
  date(value: DateInput, options?: Intl.DateTimeFormatOptions): string | null;
  time(value: DateInput, options?: Intl.DateTimeFormatOptions): string | null;
  dateTime(value: DateInput, options?: Intl.DateTimeFormatOptions): string | null;
  relativeTime(value: number, unit: Intl.RelativeTimeFormatUnit, options?: Intl.RelativeTimeFormatOptions): string;
  list(items: string[], options?: Intl.ListFormatOptions): string;
}

// Local demo mode pins the display time zone so a laptop in another zone shows the same times.
let displayTimeZone: string | undefined;

export function setDisplayTimeZone(timeZone: string | undefined): void {
  displayTimeZone = timeZone || undefined;
}

export function createFormatters(locale: Locale): Formatters {
  const intlLocale = INTL_LOCALES[locale];
  const taiwan = TAIWAN_STYLE.has(locale);
  const dateOptions = (requested: Intl.DateTimeFormatOptions) => {
    const options =
      displayTimeZone && !requested.timeZone ? { ...requested, timeZone: displayTimeZone } : requested;
    return taiwan ? numericDateOptions(options) : options;
  };

  const formatCurrency = (
    value: number | string | null | undefined,
    currency = "USD",
    { unitPrice = false, ...requested }: CurrencyOptions = {},
  ) => {
    const amount = toNumber(value) ?? 0;
    const options =
      taiwan && !unitPrice && Number.isInteger(amount)
        ? { minimumFractionDigits: 0, maximumFractionDigits: 0 }
        : requested;
    try {
      return new Intl.NumberFormat(intlLocale, {
        style: "currency",
        currency: currency || "USD",
        ...options,
      }).format(amount);
    } catch {
      // Unknown ISO code from upstream data: keep the number readable.
      return `${currency} ${new Intl.NumberFormat(intlLocale, options).format(amount)}`;
    }
  };

  return {
    locale,
    intlLocale,
    number: (value, options) => {
      const amount = toNumber(value);
      if (amount === null) {
        return String(value ?? "");
      }
      const text = new Intl.NumberFormat(intlLocale, options).format(amount);
      // Compact Chinese units read "1 萬", not "1萬".
      return taiwan ? text.replace(/(\d)(\p{Script=Han})/gu, "$1 $2") : text;
    },
    currency: formatCurrency,
    percent: (ratio, fractionDigits = 1) =>
      new Intl.NumberFormat(intlLocale, {
        style: "percent",
        minimumFractionDigits: fractionDigits,
        maximumFractionDigits: fractionDigits,
      }).format(ratio),
    date: (value, options = { year: "numeric", month: "short", day: "numeric" }) => {
      const date = toDate(value);
      return date ? new Intl.DateTimeFormat(intlLocale, dateOptions(options)).format(date) : null;
    },
    time: (value, options = { hour: "numeric", minute: "2-digit" }) => {
      const date = toDate(value);
      return date ? new Intl.DateTimeFormat(intlLocale, dateOptions(options)).format(date) : null;
    },
    dateTime: (
      value,
      options = { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" },
    ) => {
      const date = toDate(value);
      return date ? new Intl.DateTimeFormat(intlLocale, dateOptions(options)).format(date) : null;
    },
    relativeTime: (value, unit, options = { numeric: "auto" }) =>
      new Intl.RelativeTimeFormat(intlLocale, options).format(value, unit),
    list: (items, options = { style: "long", type: "conjunction" }) =>
      new Intl.ListFormat(intlLocale, options).format(items),
  };
}

/** Locale-bound formatters for the active UI language. */
export function useFormat(): Formatters {
  const { locale } = useLocale();
  return useMemo(() => createFormatters(locale), [locale]);
}
