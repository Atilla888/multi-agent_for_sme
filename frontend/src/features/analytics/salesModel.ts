import { salesRanges, type BucketSize, type DailySales, type SalesBucket, type SalesComparison, type SalesDashboardModel, type SalesHistory, type SalesRange, type SalesTotals } from "./types";

const dayMs = 86_400_000;
const isoDay = /^\d{4}-\d{2}-\d{2}$/;

function toTime(day: string): number { return Date.parse(`${day}T00:00:00Z`); }
function toDay(time: number): string { return new Date(time).toISOString().slice(0, 10); }
export function addDays(day: string, days: number): string { return toDay(toTime(day) + days * dayMs); }
/** Same day n months earlier/later, clamped to the month's end (31 Mar − 1 month = 28/29 Feb). */
export function addMonths(day: string, months: number): string {
  const date = new Date(toTime(day));
  const target = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + months, 1));
  const lastDay = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  return toDay(Date.UTC(target.getUTCFullYear(), target.getUTCMonth(), Math.min(date.getUTCDate(), lastDay)));
}
function monthStart(day: string): string { return `${day.slice(0, 7)}-01`; }
/** 0 = Monday … 6 = Sunday. */
export function weekday(day: string): number { return (new Date(toTime(day)).getUTCDay() + 6) % 7; }
function mondayOf(day: string): string { return addDays(day, -weekday(day)); }
function daysBetween(from: string, to: string): number { return Math.round((toTime(to) - toTime(from)) / dayMs) + 1; }

export function parseRange(value: string | string[] | undefined): SalesRange {
  const raw = Array.isArray(value) ? value[0] : value;
  return salesRanges.find((range) => range === raw) ?? "30d";
}

export const bucketSizeFor: Record<SalesRange, BucketSize> = { "7d": "day", "30d": "day", "90d": "week", year: "month", all: "month" };

/** The period that ends on `last`, plus the one it is compared with. */
export function periodFor(range: SalesRange, first: string, last: string): { from: string; to: string; previous: { from: string; to: string } | null } {
  if (range === "all") return { from: first, to: last, previous: null };
  if (range === "year") {
    const from = addMonths(monthStart(last), -11);
    return { from, to: last, previous: { from: addMonths(from, -12), to: addMonths(last, -12) } };
  }
  const from = range === "90d" ? addDays(mondayOf(last), -12 * 7) : addDays(last, range === "7d" ? -6 : -29);
  const length = daysBetween(from, last);
  return { from, to: last, previous: { from: addDays(from, -length), to: addDays(from, -1) } };
}

function totalsFor(byDay: ReadonlyMap<string, DailySales>, from: string, to: string): SalesTotals {
  let revenue = 0;
  let units = 0;
  for (let day = from; day <= to; day = addDays(day, 1)) {
    const sales = byDay.get(day);
    if (sales) { revenue += sales.revenue; units += sales.units; }
  }
  const days = daysBetween(from, to);
  return { revenue, units, averagePrice: units > 0 ? revenue / units : null, revenuePerDay: revenue / days, days };
}

function bucketStart(day: string, size: BucketSize): string {
  return size === "day" ? day : size === "week" ? mondayOf(day) : monthStart(day);
}
function bucketEnd(start: string, size: BucketSize): string {
  return size === "day" ? start : size === "week" ? addDays(start, 6) : addDays(addMonths(start, 1), -1);
}

function bucketsFor(byDay: ReadonlyMap<string, DailySales>, from: string, to: string, size: BucketSize): SalesBucket[] {
  const buckets: SalesBucket[] = [];
  for (let start = bucketStart(from, size); start <= to; start = addDays(bucketEnd(start, size), 1)) {
    const clippedStart = start < from ? from : start;
    const end = bucketEnd(start, size);
    const clippedEnd = end > to ? to : end;
    const totals = totalsFor(byDay, clippedStart, clippedEnd);
    buckets.push({ start: clippedStart, end: clippedEnd, revenue: totals.revenue, units: totals.units });
  }
  return buckets;
}

/**
 * The earlier bucket behind each bar. Short periods shift back by their own length, so the earlier buckets add
 * up to `previous`. A year and "all time" compare each month with the same month a year earlier.
 */
function comparisonFor(byDay: ReadonlyMap<string, DailySales>, buckets: readonly SalesBucket[], range: SalesRange, first: string, last: string, previous: { readonly from: string } | null): SalesComparison | null {
  if (range !== "all" && !previous) return null;
  const yearly = range === "year" || range === "all";
  const length = daysBetween(buckets[0]!.start, last);
  const earlier = buckets.map((bucket): SalesBucket | null => {
    const start = yearly ? addMonths(bucket.start, -12) : addDays(bucket.start, -length);
    if (start < first) return null;
    // Whole months stay whole (28 or 29 February); a month cut short by the last day is cut on the same date.
    const end = !yearly ? addDays(bucket.end, -length) : bucket.end === last ? addMonths(bucket.end, -12) : bucketEnd(monthStart(start), "month");
    const { revenue, units } = totalsFor(byDay, start, end);
    return { start, end, revenue, units };
  });
  return earlier.some(Boolean) ? { kind: yearly ? "year" : "previous", buckets: earlier } : null;
}

const emptyTotals: SalesTotals = { revenue: 0, units: 0, averagePrice: null, revenuePerDay: 0, days: 0 };

/** Everything the Reports screen draws, computed from daily sales. Days without sales count as zero. */
export function buildSalesDashboard(history: SalesHistory, range: SalesRange, source: SalesDashboardModel["source"]): SalesDashboardModel {
  const days = [...history.days.filter((day) => isoDay.test(day.day))].sort((a, b) => a.day.localeCompare(b.day));
  const base = { source, range, currency: history.currency, otherCurrencies: history.otherCurrencies, bucketSize: bucketSizeFor[range] } as const;
  const first = days[0]?.day;
  const last = days.at(-1)?.day;
  if (!first || !last) return { ...base, firstDay: null, lastDay: null, from: null, to: null, totals: emptyTotals, previous: null, buckets: [], comparison: null, weekdays: [], bestDays: [], breakdown: null };

  const byDay = new Map(days.map((day) => [day.day, day]));
  const period = periodFor(range, first, last);
  // Never compare with a period the records do not fully cover.
  const previous = period.previous && period.previous.from >= first ? { ...period.previous, totals: totalsFor(byDay, period.previous.from, period.previous.to) } : null;

  const weekdayTotals = Array.from({ length: 7 }, () => ({ revenue: 0, units: 0, count: 0 }));
  for (let day = period.from; day <= period.to; day = addDays(day, 1)) {
    const slot = weekdayTotals[weekday(day)]!;
    slot.revenue += byDay.get(day)?.revenue ?? 0;
    slot.units += byDay.get(day)?.units ?? 0;
    slot.count += 1;
  }

  const buckets = bucketsFor(byDay, period.from, period.to, base.bucketSize);

  return {
    ...base,
    firstDay: first,
    lastDay: last,
    from: period.from,
    to: period.to,
    totals: totalsFor(byDay, period.from, period.to),
    previous,
    buckets,
    comparison: comparisonFor(byDay, buckets, range, first, last, previous),
    weekdays: weekdayTotals.map((slot, index) => ({ weekday: index, averageRevenue: slot.count ? slot.revenue / slot.count : 0, averageUnits: slot.count ? slot.units / slot.count : 0 })),
    breakdown: null,
    bestDays: [...days.filter((day) => day.day >= period.from && day.day <= period.to && day.revenue > 0)].sort((a, b) => b.revenue - a.revenue || a.day.localeCompare(b.day)).slice(0, 5),
  };
}

/** Relative change from `before` to `now`, or null when there is nothing to compare with. */
export function change(now: number | null, before: number | null): number | null {
  if (now === null || before === null || before === 0) return null;
  return (now - before) / before;
}

/** Midnight at the start of a calendar day in the shop's time zone, as a UTC instant ("2025-11-30T19:00:00.000Z"). */
export function zonedDayStart(day: string, timeZone: string): string {
  const local = toTime(day);
  const offset = (time: number) => {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" }).formatToParts(new Date(time));
    const part = (type: Intl.DateTimeFormatPartTypes) => Number(parts.find((item) => item.type === type)?.value);
    return Date.UTC(part("year"), part("month") - 1, part("day"), part("hour"), part("minute"), part("second")) - time;
  };
  // Two passes settle the offset even across a daylight-saving or zone change.
  const first = local - offset(local);
  return new Date(local - offset(first)).toISOString();
}

/** The [start, end) instants that cover the days from…to (inclusive) in the shop's time zone. */
export function zonedWindow(from: string, to: string, timeZone: string): { readonly start: string; readonly end: string } {
  return { start: zonedDayStart(from, timeZone), end: zonedDayStart(addDays(to, 1), timeZone) };
}
