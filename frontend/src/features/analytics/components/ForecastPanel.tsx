"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle, StateNotice, Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import type { AppLocale } from "@/i18n/locales";
import type { SalesForecastDto } from "@/services/api/reads";
import { labelledMarks, markAt, niceScale, textWidth } from "../chartMath";
import { deltas, deltaView, weekdayInline, type TooltipView } from "../chartView";
import { formatCount, formatLongDay, formatMoney, formatMoneyShort, formatShortDay } from "../format";
import { ChartAnnouncer, ChartTooltip, phoneWidth, placeAtMark } from "./ChartTooltip";
import { ChartSwitch } from "./ChartSwitch";
import { useChartCursor, useElementWidth } from "./useChartCursor";

type Target = SalesForecastDto["target_definition"];
type Horizon = 7 | 14;
type Load = { readonly state: "loading" } | { readonly state: "failed"; readonly notReady: boolean } | { readonly state: "done"; readonly data: SalesForecastDto };

const top = 16;
const bottom = 28;
const right = 8;

type ForecastTranslator = ReturnType<typeof useTranslations<"forecast">>;

/** One reading per day: what was sold, or what is expected and the range it will probably fall in. */
export function forecastTips(t: ForecastTranslator, locale: AppLocale, data: SalesForecastDto, format: (value: number) => string): readonly TooltipView[] {
  const average = data.history.length ? data.history.reduce((sum, point) => sum + point.actual, 0) / data.history.length : 0;
  const title = (day: string) => `${formatLongDay(locale, day)}, ${weekdayInline(locale, day)}`;
  const toAverage = (value: number) => deltas([{ delta: deltaView(locale, value, average), label: t("toAverage") }]);
  return [
    ...data.history.map((point): TooltipView => ({ title: title(point.date), rows: [{ tone: "actual", value: format(point.actual), label: t("actual") }], deltas: toAverage(point.actual) })),
    ...data.series.map((point): TooltipView => ({
      title: title(point.date),
      rows: [{ tone: "predicted", value: format(point.predicted), label: t("predicted") }, { tone: "band", value: `${format(point.low)} – ${format(point.high)}`, label: t("band") }],
      deltas: toAverage(point.predicted),
    })),
  ];
}

/** Actual sales as a solid line, then the forecast as a dashed line inside its 10–90% band, read with one cursor. */
export function ForecastChart({ data, title, description, format, formatTick, locale }: { readonly data: SalesForecastDto; readonly title: string; readonly description: string; readonly format: (value: number) => string; readonly formatTick: (value: number) => string; readonly locale: AppLocale }) {
  const t = useTranslations("forecast");
  const id = useId();
  const days = [...data.history.map((point) => point.date), ...data.series.map((point) => point.date)];
  const values = [...data.history.map((point) => point.actual), ...data.series.map((point) => point.predicted)];
  const tips = forecastTips(t, locale, data, format);
  const scale = niceScale(Math.max(0, ...data.history.map((point) => point.actual), ...data.series.map((point) => point.high)));
  const left = Math.ceil(Math.max(0, ...scale.ticks.map((tick) => textWidth(formatTick(tick))))) + 12;

  const box = useRef<HTMLDivElement>(null);
  const width = useElementWidth(box, 720);
  const height = width < phoneWidth ? 240 : 280;
  const baseline = height - bottom;
  const slot = (width - left - right) / Math.max(days.length, 1);
  const cursor = useChartCursor(box, days.length, (event) => markAt(event.clientX - event.currentTarget.getBoundingClientRect().left, left, slot, days.length));
  const x = (index: number) => left + slot * (index + 0.5);
  const y = (value: number) => baseline - (value / scale.top) * (baseline - top);
  const path = (points: readonly number[], start: number) => points.map((value, index) => `${index ? "L" : "M"}${x(start + index).toFixed(1)},${y(value).toFixed(1)}`).join("");

  const offset = data.history.length;
  const actualLine = path(data.history.map((point) => point.actual), 0);
  // The forecast starts at the last actual day so the two read as one series; its range opens from the same point.
  const lastActual = data.history.at(-1)?.actual;
  const join = lastActual === undefined ? [] : [lastActual];
  const start = offset - join.length;
  const lower = [...join, ...data.series.map((point) => point.low)];
  const band = data.series.length ? `${path([...join, ...data.series.map((point) => point.high)], start)}${lower.map((value, index) => `L${x(start + index).toFixed(1)},${y(value).toFixed(1)}`).reverse().join("")}Z` : "";
  const labels = days.map((day) => formatShortDay(locale, day));
  const labelled = labelledMarks(labels, slot, [1, 2, 3, 5, 7, 10, 14, 21, 28], days.length - 1);

  const active = cursor.active;
  const predicted = active === null ? undefined : data.series[active - offset];

  return <div ref={box} className="chart-plot" style={{ height }} tabIndex={0} role="group" aria-label={title} aria-describedby={`${id}-hint`} {...cursor.handlers}>
    <span id={`${id}-hint`} className="sr-only">{t("hint")}</span>
    <svg className="chart-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={description}>
      {scale.ticks.map((tick) => <g key={tick}>
        <line className={tick === 0 ? "chart-baseline" : "chart-grid"} x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} />
        <text className="chart-tick" x={left - 8} y={y(tick)} dy="0.32em" textAnchor="end">{formatTick(tick)}</text>
      </g>)}
      {labels.map((label, index) => labelled.has(index) ? <text key={days[index]} className="chart-tick" x={Math.min(x(index), width - textWidth(label) / 2)} y={height - 8} textAnchor="middle">{label}</text> : null)}
      {offset > 0 ? <path className="chart-area" d={`${actualLine}L${x(offset - 1).toFixed(1)},${baseline}L${x(0).toFixed(1)},${baseline}Z`} /> : null}
      {band ? <path className="chart-band-range" d={band} /> : null}
      {offset > 0 && data.series.length ? <line className="chart-baseline" x1={x(offset - 1)} x2={x(offset - 1)} y1={top} y2={baseline} /> : null}
      <path className="chart-line" d={actualLine} />
      <path className="chart-line chart-line--predicted" d={path([...join, ...data.series.map((point) => point.predicted)], start)} />
      {active === null ? null : <>
        <line className="chart-crosshair" x1={x(active)} x2={x(active)} y1={top} y2={baseline} />
        {predicted ? <line className="chart-range" x1={x(active)} x2={x(active)} y1={y(predicted.high)} y2={y(predicted.low)} /> : null}
        <circle className={`chart-dot${predicted ? " chart-dot--predicted" : ""}`} cx={x(active)} cy={y(values[active]!)} r={5} />
      </>}
    </svg>
    {active === null ? null : <ChartTooltip view={tips[active]!} place={placeAtMark(x(active), top - 4)} />}
    <ChartAnnouncer view={cursor.announced && active !== null ? tips[active]! : null} />
  </div>;
}

/** The forecast block on Reports: reads GET /api/analytics/forecast and lets the owner switch pairs/revenue and 7/14 days. */
export function ForecastPanel() {
  const t = useTranslations("forecast");
  const locale = useLocale() as AppLocale;
  const [target, setTarget] = useState<Target>("CONFIRMED_ORDER_UNITS");
  const [horizon, setHorizon] = useState<Horizon>(14);
  const wanted = `${target}/${horizon}`;
  const [answer, setAnswer] = useState<{ readonly wanted: string; readonly load: Load } | null>(null);
  // While another choice loads, the previous chart stays on screen, dimmed: no jump, no flash.
  const refreshing = answer?.wanted !== wanted;
  const load: Load = answer && (!refreshing || answer.load.state === "done") ? answer.load : { state: "loading" };

  useEffect(() => {
    const controller = new AbortController();
    const setLoad = (next: Load) => setAnswer({ wanted, load: next });
    fetch(`/api/analytics/forecast?${new URLSearchParams({ horizon: String(horizon), target })}`, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) {
          const body = await response.json().catch(() => ({})) as { code?: string };
          setLoad({ state: "failed", notReady: body.code === "DEPENDENCY_UNAVAILABLE" });
          return;
        }
        setLoad({ state: "done", data: await response.json() as SalesForecastDto });
      })
      .catch((error: unknown) => { if (!(error instanceof DOMException && error.name === "AbortError")) setLoad({ state: "failed", notReady: false }); });
    return () => controller.abort();
  }, [target, horizon, wanted]);

  // What is on screen decides the format: during a refresh it is still the previous answer.
  const money = load.state === "done" && load.data.target_definition === "CONFIRMED_ORDER_VALUE";
  const unit = load.state === "done" ? load.data.unit : "KZT";
  const full = (value: number) => (money ? formatMoney(locale, value, unit) : formatCount(locale, Math.round(value)));
  const tick = (value: number) => (money ? formatMoneyShort(locale, value, unit) : formatCount(locale, Math.round(value)));

  return <Card className="forecast-panel">
    <CardHeader>
      <CardTitle>{t("title")}</CardTitle>
    </CardHeader>
    <CardContent>
      <p className="forecast-panel__subtitle">{t("subtitle")}</p>
      <div className="sales-toolbar">
        <ChartSwitch label={t("targetLabel")} value={target} onChange={setTarget} options={[{ value: "CONFIRMED_ORDER_UNITS", label: t("units") }, { value: "CONFIRMED_ORDER_VALUE", label: t("value") }]} />
        <ChartSwitch label={t("horizonLabel")} value={String(horizon)} onChange={(value) => setHorizon(value === "7" ? 7 : 14)} options={["7", "14"].map((count) => ({ value: count, label: t("days", { count }) }))} />
      </div>
      {load.state === "loading" ? <p className="forecast-panel__status" role="status">{t("loading")}</p> : null}
      {load.state === "failed" ? <StateNotice state="known-failure" title={load.notReady ? t("notReady") : t("error")} /> : null}
      {load.state === "done" ? <div className={`forecast-panel__result${refreshing ? " forecast-panel__result--refreshing" : ""}`} aria-busy={refreshing}>
        <p className="forecast-panel__total">
          <strong>{t("total", { count: String(load.data.series.length), value: full(load.data.total.predicted) })}</strong>{" "}
          <span>{t("range", { low: full(load.data.total.low), high: full(load.data.total.high) })}</span>
        </p>
        <ul className="chart-legend">
          <li><span className="chart-key chart-key--actual" aria-hidden="true" />{t("actual")}</li>
          <li><span className="chart-key chart-key--predicted" aria-hidden="true" />{t("predicted")}</li>
          <li><span className="chart-key chart-key--band" aria-hidden="true" />{t("band")}</li>
        </ul>
        <ForecastChart data={load.data} title={t("title")} description={t("chart")} format={full} formatTick={tick} locale={locale} />
        <details className="sales-details">
          <summary>{t("table.show")}</summary>
          <Table scrollLabel={t("table.show")} className="responsive-table sales-table">
            <TableCaption className="sr-only">{t("table.show")}</TableCaption>
            <TableHeader><TableRow><TableHead>{t("table.day")}</TableHead><TableHead className="cell-number">{t("predicted")}</TableHead><TableHead className="cell-number">{t("table.low")}</TableHead><TableHead className="cell-number">{t("table.high")}</TableHead></TableRow></TableHeader>
            <TableBody>{load.data.series.map((point) => <TableRow key={point.date}>
              <TableCell data-label={t("table.day")}>{formatLongDay(locale, point.date)}</TableCell>
              <TableCell data-label={t("predicted")} className="cell-number">{full(point.predicted)}</TableCell>
              <TableCell data-label={t("table.low")} className="cell-number">{full(point.low)}</TableCell>
              <TableCell data-label={t("table.high")} className="cell-number">{full(point.high)}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </details>
        <p className="rule-note">{t("from", { day: formatLongDay(locale, load.data.history_through) })}</p>
        <dl className="forecast-panel__model">
          <dt>{t("model.algorithm")}</dt><dd>{load.data.model.algorithm}</dd>
          <dt>{t("model.version")}</dt><dd>{load.data.model.version}</dd>
          <dt>{t("model.trained")}</dt><dd>{formatLongDay(locale, load.data.model.trained_through)}</dd>
          <dt>{t("model.mase")}</dt>
          <dd>{t("model.maseHint", { model: load.data.model.backtest_mase.toFixed(3), baseline: load.data.model.baseline_mase.toFixed(3) })}</dd>
        </dl>
      </div> : null}
    </CardContent>
  </Card>;
}
