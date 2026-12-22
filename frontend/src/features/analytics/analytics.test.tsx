import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { useTranslations } from "next-intl";
import { ApiError } from "@/services/api/client";
import { parseSales, parseSalesBreakdown } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { buildSalesDashboard, demoSalesDashboard, formatChange, formatMoney, loadSalesHistory, parseRange, periodFor, salesHistoryFrom, SalesDashboard, withSalesBreakdown, zonedDayStart, zonedWindow, type SalesHistory } from ".";
import { aboveChart, besideMark, besideRow, centredOn, labelledMarks, markAt, markForKey, niceScale } from "./chartMath";
import { modelRows, trendView, weekdayRows } from "./chartView";
import { tooltipText } from "./components/ChartTooltip";
import { ForecastChart, forecastTips } from "./components/ForecastPanel";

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
    expect(markup).not.toContain("chart-plot");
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
    expect(markup.match(/class="chart-row"/g)).toHaveLength(2 + 7); // two models and seven weekdays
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
    expect(markup.match(/class="chart-bar"/g)).toHaveLength(30);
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
    expect(markup.match(/class="chart-bar"/g)).toHaveLength(12);
    expect(markup.match(/class="chart-row"/g)).toHaveLength(10 + 7);
  });
});

describe("comparison with earlier sales", () => {
  /** Two full years and a bit: revenue is the day's number in the list, one item a day. */
  const days = Array.from({ length: 800 }, (_, index) => ({ day: new Date(Date.UTC(2023, 9, 22 + index)).toISOString().slice(0, 10), revenue: index + 1, units: 1 }));
  const long: SalesHistory = { currency: "KZT", otherCurrencies: [], days };

  it("lines up every bucket with the earlier one, and the earlier buckets add up to the compared total", () => {
    for (const range of ["7d", "30d", "90d", "year"] as const) {
      const model = buildSalesDashboard(long, range, "live");
      expect(model.comparison?.buckets, range).toHaveLength(model.buckets.length);
      expect(model.comparison!.buckets.reduce((sum, bucket) => sum + bucket!.revenue, 0), range).toBe(model.previous!.totals.revenue);
      expect(model.comparison!.buckets.at(0)!.start, range).toBe(model.previous!.from);
      expect(model.comparison!.buckets.at(-1)!.end, range).toBe(model.previous!.to);
    }
  });

  it("compares equal stretches: whole weeks with seven days, a short last week with as many days", () => {
    const model = buildSalesDashboard(long, "90d", "live");
    const length = (bucket: { start: string; end: string }) => (Date.parse(bucket.end) - Date.parse(bucket.start)) / 86_400_000 + 1;
    expect(model.comparison!.kind).toBe("previous");
    expect(model.comparison!.buckets.map((bucket) => length(bucket!))).toEqual(model.buckets.map(length));
  });

  it("compares months with the same month a year earlier, leap February included", () => {
    const model = buildSalesDashboard(long, "all", "live");
    expect(model.previous).toBeNull();
    expect(model.comparison!.kind).toBe("year");
    const at = (start: string) => model.comparison!.buckets[model.buckets.findIndex((bucket) => bucket.start === start)];
    expect(at("2023-10-22")).toBeNull();
    expect(at("2024-10-01")).toBeNull(); // October 2023 is only partly recorded.
    expect(at("2024-11-01")).toMatchObject({ start: "2023-11-01", end: "2023-11-30" });
    expect(at("2025-02-01")).toMatchObject({ start: "2024-02-01", end: "2024-02-29", units: 29 });
    const last = model.buckets.at(-1)!;
    expect(model.comparison!.buckets.at(-1)!.end.slice(5)).toBe(last.end.slice(5));
  });

  it("offers no comparison when the records do not reach back far enough", () => {
    expect(buildSalesDashboard(history, "year", "live").comparison).toBeNull();
    expect(buildSalesDashboard(history, "all", "live").comparison).toBeNull();
    const markup = renderToStaticMarkup(<SalesDashboard model={buildSalesDashboard(history, "all", "live")} />);
    expect(markup).not.toContain("chart-toggle");
    expect(renderToStaticMarkup(<SalesDashboard model={buildSalesDashboard(history, "30d", "live")} />)).toContain("Compare with the previous period");
  });
});

describe("what the charts say", () => {
  const model = buildSalesDashboard(history, "30d", "live");

  it("reads the period, both figures, the average and the earlier period", () => {
    const view = trendView(useTranslations("analytics"), "en", model);
    const mark = view.metrics.revenue.marks[0]!;
    expect(tooltipText(mark.tip)).toBe("2 December 2025, Tuesday; Revenue: 10\u202F000\u202F₸; Items sold: 1 pcs; 0\u202F% vs the average");
    expect(tooltipText(mark.comparedTip)).toBe("2 December 2025, Tuesday; Revenue: 10\u202F000\u202F₸; Items sold: 1 pcs; 2 November 2025: 5\u202F000\u202F₸; +100\u202F% vs the previous period; 0\u202F% vs the average");
    expect(view.metrics.units.marks[0]!.tip.rows[0]).toMatchObject({ tone: "actual", value: "1 pcs" });
    expect(view.metrics.units.scale.top).toBeGreaterThanOrEqual(1);
  });

  it("raises the scale when the earlier period was higher", () => {
    const falling: SalesHistory = { ...history, days: history.days.map((day) => ({ ...day, revenue: day.day < "2025-12-02" ? 90_000 : 10_000 })) };
    const { revenue } = trendView(useTranslations("analytics"), "en", buildSalesDashboard(falling, "30d", "live")).metrics;
    expect(revenue.scale.top).toBe(10_000);
    expect(revenue.comparedScale.top).toBeGreaterThanOrEqual(90_000);
  });

  it("orders models by revenue or by items sold, each bar measured against the longest", () => {
    const breakdown = { current: { orders: 3, revenue: 300_000, averageCheck: 100_000, topModels: [{ name: "Costly", units: 2, revenue: 200_000 }, { name: "Cheap", units: 10, revenue: 100_000 }] }, previous: null };
    const rows = modelRows(useTranslations("analytics"), "en", { ...model, breakdown });
    expect(rows.revenue.map((row) => [row.name, row.ratio])).toEqual([["Costly", 1], ["Cheap", 0.5]]);
    expect(rows.units.map((row) => [row.name, row.ratio, row.value])).toEqual([["Cheap", 1, "10 pcs"], ["Costly", 0.2, "2 pcs"]]);
    expect(tooltipText(rows.revenue[0]!.tip)).toContain("Average price: 100\u202F000\u202F₸");
  });

  it("averages items as well as revenue for each weekday and marks one best day", () => {
    const rows = weekdayRows(useTranslations("analytics"), "en", buildSalesDashboard(history, "7d", "live"));
    expect(rows).toHaveLength(7);
    expect(rows.filter((row) => row.badge)).toHaveLength(1);
    expect(tooltipText(rows[0]!.tip)).toContain("Items sold on average: 1 pcs");
  });

  it("gives the forecast its expected value and range, and past days only what was sold", () => {
    const data = {
      target_definition: "CONFIRMED_ORDER_UNITS" as const, unit: "UNITS", history_through: "2025-12-02",
      history: [{ date: "2025-12-01", actual: 10 }, { date: "2025-12-02", actual: 30 }],
      series: [{ date: "2025-12-03", predicted: 24, low: 15, high: 36 }],
      total: { predicted: 24, low: 15, high: 36 },
      model: { version: "1", algorithm: "xgb", trained_through: "2025-12-02", backtest_mase: 0.8, baseline_mase: 1 },
    };
    const text = useTranslations("forecast");
    const tips = forecastTips(text, "en", data, String).map(tooltipText);
    expect(tips).toEqual([
      "1 December 2025, Monday; Actual: 10; −50\u202F% vs the average of the days shown",
      "2 December 2025, Tuesday; Actual: 30; +50\u202F% vs the average of the days shown",
      "3 December 2025, Wednesday; Forecast: 24; Likely range: 15 – 36; +20\u202F% vs the average of the days shown",
    ]);
    const markup = renderToStaticMarkup(<ForecastChart data={data} title="Sales forecast" description="chart" format={String} formatTick={String} locale="en" />);
    expect(markup).toContain('tabindex="0"');
    expect(markup).not.toContain("NaN");
  });
});

describe("reading a chart by pointer and keyboard", () => {
  it("snaps to the slot under the pointer and to the ends outside the plot", () => {
    expect([markAt(60, 60, 10, 5), markAt(79, 60, 10, 5), markAt(0, 60, 10, 5), markAt(900, 60, 10, 5)]).toEqual([0, 1, 0, 4]);
    expect(markAt(10, 0, 10, 0)).toBeNull();
  });

  it("steps with the arrows, jumps with Home and End, stops at the ends and hides with Escape", () => {
    expect([markForKey("ArrowRight", 2, 5), markForKey("ArrowLeft", 2, 5), markForKey("ArrowRight", 4, 5), markForKey("ArrowUp", 0, 5)]).toEqual([3, 1, 4, 0]);
    expect([markForKey("Home", 3, 5), markForKey("End", 3, 5), markForKey("ArrowLeft", null, 5), markForKey("ArrowRight", null, 5)]).toEqual([0, 4, 4, 0]);
    expect(markForKey("Escape", 3, 5)).toBeNull();
    expect([markForKey("Escape", null, 5), markForKey("Tab", 3, 5), markForKey("ArrowRight", null, 0)]).toEqual([undefined, undefined, undefined]);
  });

  it("keeps the reading inside the chart", () => {
    expect(besideMark(100, 180, 700)).toBe(112);
    expect(besideMark(690, 180, 700)).toBe(498);
    for (const x of [0, 60, 165, 250, 330]) {
      const start = besideMark(x, 200, 330);
      expect(start).toBeGreaterThanOrEqual(0);
      expect(start + 200).toBeLessThanOrEqual(330);
    }
    expect([centredOn(10, 200, 330), centredOn(165, 200, 330), centredOn(325, 200, 330)]).toEqual([0, 65, 130]);
    expect(aboveChart(140, 16, 400)).toBe(-124); // clear of the bars
    expect(aboveChart(140, 16, 100)).toBe(-36); // the heading has scrolled away: stay below the top bar
    expect(aboveChart(140, 16, -50)).toBe(0);
    expect(besideRow(0, 30, 90, 300)).toBe(34);
    expect(besideRow(270, 300, 90, 300)).toBe(176);
  });

  it("thins axis labels until they do not touch", () => {
    const labels = Array.from({ length: 30 }, () => "20 дек.");
    expect(labelledMarks(labels, 9, [1, 2, 3, 5, 7, 10, 14], 29).size).toBe(5);
    expect(labelledMarks(labels, 90, [1, 2, 3], 29).size).toBe(30);
    expect([...labelledMarks(labels, 0.5, [1, 2], 29)]).toEqual([29]);
  });
});
