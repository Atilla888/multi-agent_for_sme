import { addDays, buildSalesDashboard, weekday } from "../salesModel";
import type { DailySales, SalesBreakdown, SalesDashboardModel, SalesHistory, SalesRange, SalesTotals } from "../types";

/** A fixed pseudo-random sequence, so the sample screen looks the same on every render. */
function sequence(seed: number): () => number {
  let state = seed;
  return () => { state = (state * 1_103_515_245 + 12_345) % 2_147_483_648; return state / 2_147_483_648; };
}

/** Two years of made-up daily sales for the sample screen: weekend peaks, a spring and December rise. */
export function demoSalesHistory(lastDay = "2026-11-30", days = 730): SalesHistory {
  const random = sequence(42);
  const list: DailySales[] = [];
  for (let index = days - 1; index >= 0; index -= 1) {
    const day = addDays(lastDay, -index);
    const month = Number(day.slice(5, 7));
    const season = month === 12 ? 1.45 : month >= 3 && month <= 5 ? 1.2 : month <= 2 ? 0.75 : 1;
    const week = weekday(day) >= 5 ? 1.35 : weekday(day) === 4 ? 1.15 : 1;
    const growth = 1 + (days - index) / days * 0.25;
    const units = Math.max(0, Math.round(42 * season * week * growth * (0.75 + random() * 0.5)));
    const price = 28_000 + Math.round(random() * 8) * 1_000;
    if (units > 0) list.push({ day, revenue: units * price, units });
  }
  return { currency: "KZT", days: list, otherCurrencies: [] };
}

const demoModels = ["Classic Runner", "Street Court Low", "Trail Pro GTX", "City Walker", "Retro High", "Daily Trainer", "Canvas Slip-On", "Studio Knit", "Park Jogger", "Kids Light"] as const;

/** A made-up breakdown that matches the sample totals: about 1.3 items per order, ten models with falling shares. */
function demoBreakdown(totals: SalesTotals): SalesBreakdown {
  const orders = Math.round(totals.units / 1.3);
  const shares = demoModels.map((_, index) => 0.14 * 0.86 ** index);
  return {
    orders,
    revenue: totals.revenue,
    averageCheck: orders ? totals.revenue / orders : null,
    topModels: demoModels.map((name, index) => ({ name, units: Math.round(totals.units * shares[index]!), revenue: Math.round(totals.revenue * shares[index]!) })),
  };
}

/** The sample Reports screen: made-up history and breakdown, labelled as sample data. */
export function demoSalesDashboard(range: SalesRange): SalesDashboardModel {
  const model = buildSalesDashboard(demoSalesHistory(), range, "sample");
  return { ...model, breakdown: { current: demoBreakdown(model.totals), previous: model.previous ? demoBreakdown(model.previous.totals) : null } };
}
