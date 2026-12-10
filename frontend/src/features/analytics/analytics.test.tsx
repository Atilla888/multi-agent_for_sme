import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ApiError } from "@/services/api/client";
import { parseSales, parseSalesBreakdown } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { buildSalesDashboard, demoSalesDashboard, formatChange, formatMoney, loadSalesHistory, parseRange, periodFor, salesHistoryFrom, SalesDashboard, withSalesBreakdown, zonedDayStart, zonedWindow, type SalesHistory } from ".";
import { niceScale } from "./components/SalesCharts";

const report = (target: "CONFIRMED_ORDER_VALUE" | "CONFIRMED_ORDER_UNITS", series: { period: string; currency: string; value: string }[]) =>
  parseSales({ series, target_definition: target, included_statuses: ["CONFIRMED"], event_timestamp: "orders.created_at", cutoff: "2026-01-01T00:00:00Z", as_of: "2026-01-01T00:00:00Z", granularity: "DAY", currency_scope: "PER_CURRENCY", product_id: null });

/** 1 Dec 2025 … 31 Dec 2025 at 10 000 ₸ and 1 item a day, plus November at half that. */
const history: SalesHistory = {
  currency: "KZT",
  otherCurrencies: [],
  days: [
    ...Array.from({ length: 30 }, (_, index) => ({ day: `2025-11-${String(index + 1).padStart(2, "0")}`, revenue: 5_000, units: 1 })),
    ...Array.from({ length: 31 }, (_, index) => ({ day: `2025-12-${String(index + 1).padStart(2, "0")}`, revenue: 10_000, units: 1 })),
  ],
};

describe("sales periods", () => {
  it("ends every period on the last day with sales, not on today", () => {
    expect(periodFor("7d", "2023-01-01", "2025-12-30")).toEqual({ from: "2025-12-24", to: "2025-12-30", previous: { from: "2025-12-17", to: "2025-12-23" } });
    expect(periodFor("30d", "2023-01-01", "2025-12-30").from).toBe("2025-12-01");
    expect(periodFor("year", "2023-01-01", "2025-12-30")).toEqual({ from: "2025-01-01", to: "2025-12-30", previous: { from: "2024-01-01", to: "2024-12-30" } });
    expect(periodFor("all", "2023-01-01", "2025-12-30")).toEqual({ from: "2023-01-01", to: "2025-12-30", previous: null });
  });

  it("starts 3 months on a Monday so weekly bars are whole weeks", () => {
    const period = periodFor("90d", "2023-01-01", "2025-12-30"); // 30 Dec 2025 is a Tuesday.
    expect(new Date(`${period.from}T00:00:00Z`).getUTCDay()).toBe(1);
    expect(period.from).toBe("2025-10-06"); // 13 whole weeks
  });

  it("falls back to 30 days for an unknown period", () => {
    expect(parseRange("year")).toBe("year");
    expect(parseRange(["7d"])).toBe("7d");
    expect(parseRange("forecast")).toBe("30d");
    expect(parseRange(undefined)).toBe("30d");
  });
});

describe("sales dashboard figures", () => {
  it("totals the period and compares it with the one before", () => {
    const model = buildSalesDashboard(history, "30d", "live");
    expect([model.from, model.to]).toEqual(["2025-12-02", "2025-12-31"]);
    expect(model.totals).toMatchObject({ revenue: 300_000, units: 30, averagePrice: 10_000, revenuePerDay: 10_000, days: 30 });
    expect(model.previous?.totals.revenue).toBe(5_000 * 29 + 10_000); // 2 Nov … 1 Dec
    expect(model.buckets).toHaveLength(30);
    expect(model.bestDays).toHaveLength(5);
  });

  it("counts days without sales as zero and never compares with a period the records do not cover", () => {
    const model = buildSalesDashboard({ ...history, days: history.days.filter((day) => day.day !== "2025-12-25") }, "7d", "live");
    expect(model.totals.revenue).toBe(60_000);
    expect(model.buckets.find((bucket) => bucket.start === "2025-12-25")?.revenue).toBe(0);
    expect(buildSalesDashboard(history, "year", "live").previous).toBeNull();
  });

  it("groups by month for a year and averages each weekday", () => {
    const model = buildSalesDashboard(history, "all", "live");
    expect(model.bucketSize).toBe("month");
    expect(model.buckets.map((bucket) => [bucket.start, bucket.revenue])).toEqual([["2025-11-01", 150_000], ["2025-12-01", 310_000]]);
    expect(model.weekdays).toHaveLength(7);
  });

  it("shows an empty state, not zeros, when the shop has no sales", () => {
    const model = buildSalesDashboard({ currency: "KZT", days: [], otherCurrencies: [] }, "30d", "live");
    expect(model.from).toBeNull();
    const markup = renderToStaticMarkup(<SalesDashboard model={model} />);
    expect(markup).toContain("No sales yet");
    expect(markup).not.toContain("sales-chart");
  });
});

describe("reading sales from the backend", () => {
  it("asks for every day of revenue and items sold, and keeps the main currency only", async () => {
    const value = report("CONFIRMED_ORDER_VALUE", [
      { period: "2025-12-01T00:00:00", currency: "KZT", value: "704870.0000" },
      { period: "2025-12-01T00:00:00", currency: "USD", value: "12.00" },
      { period: "2025-12-02T00:00:00", currency: "KZT", value: "100000.00" },
    ]);
    const units = report("CONFIRMED_ORDER_UNITS", [{ period: "2025-12-01T00:00:00", currency: "KZT", value: "23.0000" }, { period: "2025-12-01T00:00:00", currency: "USD", value: "1.0000" }]);
    const sales = vi.fn().mockImplementation(async (query: URLSearchParams) => (query.get("target") === "CONFIRMED_ORDER_VALUE" ? value : units));
    const loaded = await loadSalesHistory({ sales }, new Date("2026-12-10T12:00:00Z"));
    expect(sales).toHaveBeenCalledTimes(2);
    const query = sales.mock.calls[0]![0] as URLSearchParams;
    expect(query.get("granularity")).toBe("DAY");
    expect(query.get("end")).toBe("2026-12-12T00:00:00.000Z");
    expect(loaded).toEqual({ currency: "KZT", otherCurrencies: ["USD"], days: [{ day: "2025-12-01", revenue: 704_870, units: 23 }, { day: "2025-12-02", revenue: 100_000, units: 0 }] });
    expect(salesHistoryFrom(report("CONFIRMED_ORDER_VALUE", []), report("CONFIRMED_ORDER_UNITS", [])).days).toEqual([]);
  });
});

describe("orders, average check and top models", () => {
  const dto = parseSalesBreakdown({ orders: 1482, value: "113788120.0000", average_check: "76780.1080", top_models: [{ name: "New Balance 9060", units: "109.0000", value: "9616840.0000" }, { name: "On Cloud 5", units: "80.0000", value: "6676000.0000" }] });

  it("asks for the shop's own calendar days, so the totals match the daily report", () => {
    expect(zonedWindow("2025-12-01", "2025-12-30", "Asia/Almaty")).toEqual({ start: "2025-11-30T19:00:00.000Z", end: "2025-12-30T19:00:00.000Z" });
    expect(zonedDayStart("2023-06-01", "Asia/Almaty")).toBe("2023-05-31T18:00:00.000Z"); // Almaty was UTC+6 until March 2024.
    expect(zonedDayStart("2025-12-01", "UTC")).toBe("2025-12-01T00:00:00.000Z");
  });

  it("reads the current and the compared period, and keeps the dashboard when the breakdown fails", async () => {
    const salesBreakdown = vi.fn().mockResolvedValue(dto);
    const model = await withSalesBreakdown(buildSalesDashboard(history, "30d", "live"), { salesBreakdown }, "Asia/Almaty");
    expect(salesBreakdown).toHaveBeenCalledTimes(2);
    expect((salesBreakdown.mock.calls[0]![0] as URLSearchParams).get("limit")).toBe("10");
    expect(model.breakdown?.current).toMatchObject({ orders: 1482, averageCheck: 76780.108 });
    const failed = await withSalesBreakdown(buildSalesDashboard(history, "30d", "live"), { salesBreakdown: vi.fn().mockRejectedValue(new ApiError("down", 503, null)) }, "Asia/Almaty");
    expect(failed.breakdown).toBeNull();
    expect(renderToStaticMarkup(<SalesDashboard model={failed} />)).toContain("Could not be loaded right now");
  });

  it("shows orders, the average check and each model's bar, items and share of revenue", async () => {
    const model = await withSalesBreakdown(buildSalesDashboard(history, "30d", "live"), { salesBreakdown: vi.fn().mockResolvedValue(dto) }, "Asia/Almaty");
    const markup = renderToStaticMarkup(<SalesDashboard model={model} />);
    for (const text of ["Orders", "1\u202F482", "Average check", "76\u202F780\u202F₸", "Best-selling models", "New Balance 9060", "9\u202F616\u202F840\u202F₸", "109 pcs", "8.5\u202F% of revenue"]) expect(markup).toContain(text);
    expect(markup.match(/class="sales-models__row"/g)).toHaveLength(2);
    expect(markup).toContain("width:100%");
  });
});

describe("numbers for the owner", () => {
  it("writes tenge with thin-space thousands and a signed change", () => {
    expect(formatMoney("ru", 1_234_567.4, "KZT")).toBe("1 234 567 ₸");
    expect(formatMoney("kk", 1_234_567, "KZT")).toBe("1 234 567 ₸");
    expect(formatMoney("en", 1_234_567, "KZT")).toBe("1 234 567 ₸");
    expect(formatChange("ru", 0.124)).toBe("+12 %");
    expect(formatChange("ru", -0.031)).toBe("−3,1 %");
  });

  it("puts round numbers on the chart axis", () => {
    expect(niceScale(118_000_000)).toEqual({ top: 125_000_000, ticks: [0, 25_000_000, 50_000_000, 75_000_000, 100_000_000, 125_000_000] });
    expect(niceScale(80)).toEqual({ top: 80, ticks: [0, 20, 40, 60, 80] });
    expect(niceScale(0).top).toBe(1);
  });
});

describe("the Reports screen", () => {
  const model = buildSalesDashboard(history, "30d", "live");

  it("shows the key figures, the change and the charts with real values", () => {
    const markup = renderToStaticMarkup(<SalesDashboard model={model} />);
    for (const text of ["Revenue", "Items sold", "Orders", "Average check", "300 000 ₸", "By day of the week", "Best days", "Show all figures"]) expect(markup).toContain(text);
    expect(markup).toContain("sales-kpi__change--up");
    expect(markup).toContain('aria-current="page"');
    expect(markup).toContain('href="/analytics?range=year"');
    expect(markup.match(/class="sales-chart__bar"/g)).toHaveLength(30);
    expect(markup).not.toMatch(/forecast|predict/i);
  });

  it("speaks Russian and Kazakh with nothing left in English", () => {
    const ru = withLocale("ru", () => renderToStaticMarkup(<SalesDashboard model={model} />));
    const kk = withLocale("kk", () => renderToStaticMarkup(<SalesDashboard model={model} />));
    for (const text of ["Отчёты", "Выручка", "Продано, шт.", "Заказы", "Средний чек", "7 дней", "Всё время", "к прошлым 30 дням", "По дням недели", "Самые удачные дни"]) expect(ru).toContain(text);
    for (const text of ["Есептер", "Түсім", "Сатылғаны, дана", "Барлық уақыт", "Апта күндері бойынша"]) expect(kk).toContain(text);
    for (const markup of [ru, kk]) {
      expect(markup).not.toMatch(/прогноз|болжам/i);
      for (const english of ["Revenue", "Items sold", "All time", "Best days", "Show all figures", "No sales yet"]) expect(markup).not.toContain(english);
    }
  });

  it("labels the sample screen as sample data and keeps it in sample mode", () => {
    const markup = renderToStaticMarkup(<SalesDashboard model={demoSalesDashboard("year")} />);
    expect(markup).toContain("Sample data");
    expect(markup).toContain('href="/analytics?range=7d&amp;mode=fixture"');
    expect(markup.match(/class="sales-chart__bar"/g)).toHaveLength(12);
    expect(markup.match(/class="sales-models__row"/g)).toHaveLength(10);
  });
});
