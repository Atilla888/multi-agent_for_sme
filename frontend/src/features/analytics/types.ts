/** Periods the owner can pick. Each ends on the last day that has sales, not on today. */
export const salesRanges = ["7d", "30d", "90d", "year", "all"] as const;
export type SalesRange = (typeof salesRanges)[number];

/** How the revenue chart groups days: by day for short periods, by week or month for long ones. */
export type BucketSize = "day" | "week" | "month";

/** Confirmed sales of one day ("YYYY-MM-DD", the shop's own calendar day). */
export interface DailySales {
  readonly day: string;
  readonly revenue: number;
  readonly units: number;
}

/** Every day with confirmed sales, in the shop's main currency. Other currencies are named, never converted. */
export interface SalesHistory {
  readonly currency: string;
  readonly days: readonly DailySales[];
  readonly otherCurrencies: readonly string[];
}

export interface SalesTotals {
  readonly revenue: number;
  readonly units: number;
  /** Revenue divided by items sold; null when nothing was sold. */
  readonly averagePrice: number | null;
  /** Revenue divided by calendar days in the period (days without sales count as zero). */
  readonly revenuePerDay: number;
  readonly days: number;
}

/** One bar of the revenue chart: a day, a week (Monday first) or a month, clipped to the period. */
export interface SalesBucket {
  readonly start: string;
  readonly end: string;
  readonly revenue: number;
  readonly units: number;
}

export interface WeekdaySales {
  /** 0 = Monday … 6 = Sunday. */
  readonly weekday: number;
  /** Average revenue on one such day in the period. */
  readonly averageRevenue: number;
  /** Average items sold on one such day in the period. */
  readonly averageUnits: number;
}

/** The earlier bucket each bucket is compared with, in the same order; null where the records do not cover it. */
export interface SalesComparison {
  /** "previous" = the period just before; "year" = the same dates a year earlier. */
  readonly kind: "previous" | "year";
  readonly buckets: readonly (SalesBucket | null)[];
}

/** Orders and best-selling models of one period, from GET /analytics/breakdown. */
export interface SalesBreakdown {
  readonly orders: number;
  readonly revenue: number;
  /** Revenue per order; null when there were no orders. */
  readonly averageCheck: number | null;
  /** Up to ten models (product name without colour and size), highest revenue first. */
  readonly topModels: readonly { readonly name: string; readonly units: number; readonly revenue: number }[];
}

export interface SalesDashboardModel {
  readonly source: "live" | "sample";
  readonly range: SalesRange;
  readonly currency: string;
  readonly otherCurrencies: readonly string[];
  /** First and last day with sales; null when the shop has no confirmed sales yet. */
  readonly firstDay: string | null;
  readonly lastDay: string | null;
  readonly from: string | null;
  readonly to: string | null;
  readonly bucketSize: BucketSize;
  readonly totals: SalesTotals;
  /** The period just before (or the same dates a year ago, for "year"); null when there is no full one to compare with. */
  readonly previous: { readonly from: string; readonly to: string; readonly totals: SalesTotals } | null;
  readonly buckets: readonly SalesBucket[];
  /** What each bucket is compared with on the chart; null when no earlier sales cover any of them. */
  readonly comparison: SalesComparison | null;
  readonly weekdays: readonly WeekdaySales[];
  /** Up to five days with the highest revenue in the period. */
  readonly bestDays: readonly DailySales[];
  /** Orders, average check and top models for the period (and the compared one); null when they could not be read. */
  readonly breakdown: { readonly current: SalesBreakdown; readonly previous: SalesBreakdown | null } | null;
}
