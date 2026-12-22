import type { useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/locales";
import { niceScale } from "./chartMath";
import { formatChange, formatCount, formatLongDay, formatMoney, formatMoneyShort, formatMonth, formatShortDay, formatShortMonth, formatWeekday, formatYear } from "./format";
import { change, weekday } from "./salesModel";
import type { BucketSize, SalesBucket, SalesDashboardModel } from "./types";

/**
 * Turns the sales model into ready-made text and numbers for the interactive charts. It runs on the server,
 * so the browser never formats money or dates itself and cannot disagree with the server's markup.
 */
export type Translator = ReturnType<typeof useTranslations<"analytics">>;

export const metrics = ["revenue", "units"] as const;
export type Metric = (typeof metrics)[number];

export interface DeltaView { readonly direction: "up" | "down" | "flat"; readonly text: string }
export type SeriesTone = "actual" | "previous" | "predicted" | "band";
export interface TooltipView {
  readonly title: string;
  readonly rows: readonly { readonly tone?: SeriesTone; readonly value: string; readonly label: string }[];
  readonly deltas: readonly { readonly delta: DeltaView; readonly label: string }[];
}

export interface TrendMark {
  readonly value: number;
  /** Short text for the label over the highest bar. */
  readonly short: string;
  readonly previous: number | null;
  readonly tip: TooltipView;
  /** The same reading with the earlier period; equal to `tip` when there is none for this bar. */
  readonly comparedTip: TooltipView;
}
export interface ScaleView { readonly top: number; readonly ticks: readonly { readonly value: number; readonly label: string }[] }
export interface TrendView {
  readonly keys: readonly string[];
  readonly labels: readonly string[];
  /** Axis labels may appear every n marks for these n, counted from `labelAnchor`. */
  readonly labelSteps: readonly number[];
  readonly labelAnchor: number;
  readonly metrics: Readonly<Record<Metric, { readonly marks: readonly TrendMark[]; readonly average: { readonly value: number; readonly text: string }; readonly scale: ScaleView; readonly comparedScale: ScaleView }>>;
  readonly comparison: "previous" | "year" | null;
}

export interface BarRow {
  readonly key: string;
  readonly name: string;
  readonly badge?: string;
  /** Bar length, 0…1. */
  readonly ratio: number;
  readonly value: string;
  readonly note?: string;
  readonly tip: TooltipView;
}

export function deltaView(locale: AppLocale, now: number, before: number | null): DeltaView | null {
  const ratio = change(now, before);
  if (ratio === null) return null;
  const direction = Math.abs(ratio) < 0.0005 ? "flat" : ratio > 0 ? "up" : "down";
  return { direction, text: formatChange(locale, direction === "flat" ? 0 : ratio) };
}

/** Drops the comparisons that cannot be made (nothing to divide by). */
export function deltas(items: readonly { readonly delta: DeltaView | null; readonly label: string }[]): TooltipView["deltas"] {
  return items.flatMap(({ delta, label }) => delta ? [{ delta, label }] : []);
}

export function bucketName(t: Translator, locale: AppLocale, bucket: SalesBucket, size: BucketSize): string {
  if (size === "day") return formatLongDay(locale, bucket.start);
  if (size === "week") return t("week", { from: formatShortDay(locale, bucket.start), to: formatShortDay(locale, bucket.end) });
  return formatMonth(locale, bucket.start);
}

/** The weekday inside a phrase: "суббота" in Russian and Kazakh, "Saturday" in English. */
export function weekdayInline(locale: AppLocale, day: string): string {
  const name = formatWeekday(locale, weekday(day), "long");
  return locale === "en" ? name : name.toLocaleLowerCase(locale);
}

function axisLabels(locale: AppLocale, buckets: readonly SalesBucket[], size: BucketSize): Pick<TrendView, "labels" | "labelSteps" | "labelAnchor"> {
  if (size !== "month") return { labels: buckets.map((bucket) => formatShortDay(locale, bucket.start)), labelSteps: size === "day" ? [1, 2, 3, 5, 7, 10, 14] : [1, 2, 3, 4], labelAnchor: buckets.length - 1 };
  const january = buckets.findLastIndex((bucket) => bucket.start.slice(5, 7) === "01");
  // January carries the year, so a long chart reads "2025 · Apr · Jul · Oct · 2026".
  return {
    labels: buckets.map((bucket, index) => bucket.start.slice(5, 7) === "01" && (index > 0 || buckets.length > 12) ? formatYear(locale, bucket.start) : formatShortMonth(locale, bucket.start)),
    labelSteps: [1, 3, 6, 12],
    labelAnchor: january === -1 ? buckets.length - 1 : january,
  };
}

export function trendView(t: Translator, locale: AppLocale, model: SalesDashboardModel): TrendView {
  const { buckets, bucketSize, comparison, currency } = model;
  const earlier = comparison?.buckets ?? [];
  const text = {
    revenue: (value: number) => formatMoney(locale, value, currency),
    units: (value: number) => t("unitsValue", { value: formatCount(locale, value) }),
  };
  const short = {
    revenue: (value: number) => formatMoneyShort(locale, value, currency),
    units: (value: number) => formatCount(locale, value),
  };
  const scale = (metric: Metric, max: number): ScaleView => {
    const { top, ticks } = niceScale(max);
    return { top, ticks: ticks.map((value) => ({ value, label: short[metric](value) })) };
  };

  const build = (metric: Metric) => {
    const other: Metric = metric === "revenue" ? "units" : "revenue";
    const values = buckets.map((bucket) => bucket[metric]);
    const average = buckets.length ? values.reduce((sum, value) => sum + value, 0) / buckets.length : 0;
    const max = Math.max(0, ...values);
    const marks = buckets.map((bucket, index): TrendMark => {
      const before = earlier[index] ?? null;
      const name = bucketName(t, locale, bucket, bucketSize);
      const title = bucketSize === "day" ? `${name}, ${weekdayInline(locale, bucket.start)}` : name;
      const own = [
        { tone: "actual" as const, value: text[metric](bucket[metric]), label: t(`metric.${metric}`) },
        { value: text[other](bucket[other]), label: t(`metric.${other}`) },
      ];
      const toAverage = { delta: deltaView(locale, bucket[metric], average), label: t("tooltip.toAverage") };
      const tip: TooltipView = { title, rows: own, deltas: deltas([toAverage]) };
      return {
        value: bucket[metric],
        short: short[metric](bucket[metric]),
        previous: before ? before[metric] : null,
        tip,
        comparedTip: before && comparison ? {
          title,
          rows: [...own, { tone: "previous", value: text[metric](before[metric]), label: bucketName(t, locale, before, bucketSize) }],
          deltas: deltas([{ delta: deltaView(locale, bucket[metric], before[metric]), label: t(`tooltip.to.${comparison.kind}`) }, toAverage]),
        } : tip,
      };
    });
    return { marks, average: { value: average, text: text[metric](average) }, scale: scale(metric, max), comparedScale: scale(metric, Math.max(max, ...earlier.map((bucket) => bucket?.[metric] ?? 0))) };
  };

  return { keys: buckets.map((bucket) => bucket.start), ...axisLabels(locale, buckets, bucketSize), metrics: { revenue: build("revenue"), units: build("units") }, comparison: comparison?.kind ?? null };
}

/** The best-selling models as bars, ordered by revenue and by items sold. The same models in both orders. */
export function modelRows(t: Translator, locale: AppLocale, model: SalesDashboardModel): Readonly<Record<Metric, readonly BarRow[]>> {
  const current = model.breakdown?.current;
  const items = current?.topModels ?? [];
  const whole = { revenue: current?.revenue ?? 0, units: model.totals.units };
  const money = (value: number) => formatMoney(locale, value, model.currency);
  const pieces = (value: number) => t("unitsValue", { value: formatCount(locale, value) });
  const share = (metric: Metric, value: number) => whole[metric] > 0 ? formatChange(locale, value / whole[metric], false) : "—";
  const rows = (metric: Metric): BarRow[] => {
    const max = Math.max(1, ...items.map((item) => item[metric]));
    return [...items].sort((a, b) => b[metric] - a[metric]).map((item) => ({
      key: item.name,
      name: item.name,
      ratio: item[metric] / max,
      value: metric === "revenue" ? money(item.revenue) : pieces(item.units),
      note: `${metric === "revenue" ? pieces(item.units) : money(item.revenue)} · ${t(`models.share.${metric}`, { value: share(metric, item[metric]) })}`,
      tip: {
        title: item.name,
        rows: [
          { tone: "actual", value: metric === "revenue" ? money(item.revenue) : pieces(item.units), label: t(`metric.${metric}`) },
          metric === "revenue" ? { value: pieces(item.units), label: t("metric.units") } : { value: money(item.revenue), label: t("metric.revenue") },
          ...(item.units > 0 ? [{ value: money(item.revenue / item.units), label: t("tooltip.averagePrice") }] : []),
          { value: share("revenue", item.revenue), label: t("tooltip.shareOfRevenue") },
          { value: share("units", item.units), label: t("tooltip.shareOfUnits") },
        ],
        deltas: [],
      },
    }));
  };
  return { revenue: rows("revenue"), units: rows("units") };
}

/** Average revenue on each day of the week, Monday first. */
export function weekdayRows(t: Translator, locale: AppLocale, model: SalesDashboardModel): readonly BarRow[] {
  const max = Math.max(0, ...model.weekdays.map((day) => day.averageRevenue));
  const best = max > 0 ? model.weekdays.findIndex((day) => day.averageRevenue === max) : -1;
  return model.weekdays.map((day, index) => {
    const name = formatWeekday(locale, day.weekday, "long");
    const value = formatMoney(locale, day.averageRevenue, model.currency);
    return {
      key: String(day.weekday),
      name,
      ...(index === best ? { badge: t("charts.bestWeekday") } : {}),
      ratio: max > 0 ? day.averageRevenue / max : 0,
      value,
      tip: {
        title: name,
        rows: [
          { tone: "actual", value, label: t("tooltip.averageRevenue") },
          { value: t("unitsValue", { value: formatCount(locale, day.averageUnits) }), label: t("tooltip.averageUnits") },
        ],
        deltas: deltas([{ delta: deltaView(locale, day.averageRevenue, model.totals.revenuePerDay), label: t("tooltip.toAverageDay") }]),
      },
    };
  });
}
