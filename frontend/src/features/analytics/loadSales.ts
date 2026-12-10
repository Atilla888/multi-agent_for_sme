import { ApiError } from "@/services/api/client";
import type { SalesBreakdownDto, SalesDto, readApi } from "@/services/api/reads";
import { buildSalesDashboard, zonedWindow } from "./salesModel";
import type { DailySales, SalesBreakdown, SalesDashboardModel, SalesHistory, SalesRange } from "./types";

type SalesApi = Pick<ReturnType<typeof readApi>, "sales" | "salesBreakdown" | "business">;

/** Far enough back to include any shop's first sale; the report only returns days that have sales. */
const historyStart = "2000-01-01T00:00:00.000Z";

/**
 * Reads every day of confirmed sales (revenue and items sold) with two calls to GET /analytics/sales.
 * The dashboard then works out any period, comparison and grouping from these days.
 */
export async function loadSalesHistory(api: Pick<SalesApi, "sales">, now: Date = new Date()): Promise<SalesHistory> {
  const end = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 2)).toISOString();
  const query = (target: SalesDto["target_definition"]) => new URLSearchParams({ start: historyStart, end, granularity: "DAY", target });
  const [value, units] = await Promise.all([api.sales(query("CONFIRMED_ORDER_VALUE")), api.sales(query("CONFIRMED_ORDER_UNITS"))]);
  return salesHistoryFrom(value, units);
}

/** Merges the revenue and units reports into one row per day, in the currency with the most revenue. */
export function salesHistoryFrom(value: SalesDto, units: SalesDto): SalesHistory {
  const revenueByCurrency = new Map<string, number>();
  for (const point of value.series) revenueByCurrency.set(point.currency, (revenueByCurrency.get(point.currency) ?? 0) + Number(point.value));
  const ranked = [...revenueByCurrency.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const currency = ranked[0]?.[0] ?? "KZT";

  const days = new Map<string, { revenue: number; units: number }>();
  const row = (day: string) => days.get(day) ?? days.set(day, { revenue: 0, units: 0 }).get(day)!;
  for (const point of value.series) if (point.currency === currency) row(point.period.slice(0, 10)).revenue += Number(point.value);
  for (const point of units.series) if (point.currency === currency) row(point.period.slice(0, 10)).units += Number(point.value);

  const list: DailySales[] = [...days.entries()].map(([day, sales]) => ({ day, ...sales })).sort((a, b) => a.day.localeCompare(b.day));
  return { currency, days: list, otherCurrencies: ranked.slice(1).map(([code]) => code) };
}

export function salesBreakdownFrom(dto: SalesBreakdownDto): SalesBreakdown {
  return {
    orders: dto.orders,
    revenue: Number(dto.value),
    averageCheck: dto.average_check === null ? null : Number(dto.average_check),
    topModels: dto.top_models.map((model) => ({ name: model.name, units: Number(model.units), revenue: Number(model.value) })),
  };
}

function validTimeZone(timeZone: string): string {
  try { new Intl.DateTimeFormat("en-US", { timeZone }); return timeZone; } catch { return "UTC"; }
}

/**
 * Orders, average check and top models for the shown period and the compared one (GET /analytics/breakdown).
 * Days are the shop's own calendar days, as in the sales report. If the breakdown cannot be read, the rest
 * of the dashboard still shows and those tiles say so.
 */
export async function withSalesBreakdown(model: SalesDashboardModel, api: Pick<SalesApi, "salesBreakdown">, timeZone: string): Promise<SalesDashboardModel> {
  if (!model.from || !model.to) return model;
  const zone = validTimeZone(timeZone);
  const read = async (from: string, to: string) => {
    const window = zonedWindow(from, to, zone);
    return salesBreakdownFrom(await api.salesBreakdown(new URLSearchParams({ start: window.start, end: window.end, limit: "10" })));
  };
  try {
    const [current, previous] = await Promise.all([read(model.from, model.to), model.previous ? read(model.previous.from, model.previous.to) : Promise.resolve(null)]);
    return { ...model, breakdown: { current, previous } };
  } catch (error) {
    if (error instanceof ApiError) return model;
    throw error;
  }
}

/** Everything the live Reports screen needs: daily history, the shop's time zone, then the period's breakdown. */
export async function loadSalesDashboard(api: SalesApi, range: SalesRange, now: Date = new Date()): Promise<SalesDashboardModel> {
  const [history, business] = await Promise.all([loadSalesHistory(api, now), api.business()]);
  return withSalesBreakdown(buildSalesDashboard(history, range, "live"), api, business.timezone);
}
