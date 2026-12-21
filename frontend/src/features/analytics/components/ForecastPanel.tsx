"use client";

import { useEffect, useId, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle, StateNotice } from "@/components/ui";
import type { AppLocale } from "@/i18n/locales";
import type { SalesForecastDto } from "@/services/api/reads";
import { formatCount, formatLongDay, formatMoney, formatMoneyShort, formatShortDay } from "../format";
import { niceScale } from "./SalesCharts";

type Target = SalesForecastDto["target_definition"];
type Horizon = 7 | 14;
type Load = { readonly state: "loading" } | { readonly state: "failed"; readonly notReady: boolean } | { readonly state: "done"; readonly data: SalesForecastDto };

const width = 720;
const height = 260;
const left = 76;
const right = 12;
const top = 20;
const bottom = 30;

const ink = {
  actual: "var(--chart-actual, #42648f)",
  forecast: "var(--chart-forecast, #c2410c)",
  grid: "var(--border, #e6e4df)",
  muted: "var(--foreground-muted, #6b6862)",
} as const;

/** Actual sales as a solid line, then the forecast as a dashed line inside its 10–90% band. */
export function ForecastChart({ data, title, description, formatTick, locale }: { readonly data: SalesForecastDto; readonly title: string; readonly description: string; readonly formatTick: (value: number) => string; readonly locale: AppLocale }) {
  const id = useId();
  const days = [...data.history.map((point) => point.date), ...data.series.map((point) => point.date)];
  const max = Math.max(0, ...data.history.map((point) => point.actual), ...data.series.map((point) => point.high));
  const scale = niceScale(max);
  const slot = (width - left - right) / Math.max(days.length, 1);
  const x = (index: number) => left + slot * (index + 0.5);
  const y = (value: number) => top + (height - top - bottom) * (1 - value / scale.top);
  const offset = data.history.length;
  const path = (values: readonly number[], start: number) => values.map((value, index) => `${index ? "L" : "M"}${x(start + index).toFixed(1)},${y(value).toFixed(1)}`).join("");
  // The forecast line starts at the last actual day so the two read as one series.
  const lastActual = data.history.at(-1)?.actual ?? 0;
  const forecastLine = path([lastActual, ...data.series.map((point) => point.predicted)], offset - 1);
  const band = data.series.length
    ? `${path(data.series.map((point) => point.high), offset)}${[...data.series].reverse().map((point, index) => `L${x(offset + data.series.length - 1 - index).toFixed(1)},${y(point.low).toFixed(1)}`).join("")}Z`
    : "";
  const labelEvery = Math.max(1, Math.ceil(days.length / 8));
  return <svg className="sales-chart sales-chart--line" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-title ${id}-desc`}>
    <title id={`${id}-title`}>{title}</title>
    <desc id={`${id}-desc`}>{description}</desc>
    {scale.ticks.map((tick) => <g key={tick}>
      <line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} style={{ stroke: ink.grid, strokeWidth: 1, strokeDasharray: tick === 0 ? undefined : "2 4" }} />
      <text x={left - 8} y={y(tick)} dy="0.32em" textAnchor="end" style={{ fill: ink.muted, fontSize: 11 }}>{formatTick(tick)}</text>
    </g>)}
    {days.map((day, index) => (days.length - 1 - index) % labelEvery === 0
      ? <text key={day} x={x(index)} y={height - 10} textAnchor="middle" style={{ fill: ink.muted, fontSize: 11 }}>{formatShortDay(locale, day)}</text>
      : null)}
    <line x1={x(offset - 0.5)} x2={x(offset - 0.5)} y1={top} y2={height - bottom} style={{ stroke: ink.muted, strokeWidth: 1, strokeDasharray: "3 3", opacity: 0.6 }} aria-hidden="true" />
    {band ? <path d={band} style={{ fill: ink.forecast, opacity: 0.14 }} /> : null}
    <path d={path(data.history.map((point) => point.actual), 0)} style={{ fill: "none", stroke: ink.actual, strokeWidth: 2, strokeLinejoin: "round" }} />
    <path d={forecastLine} style={{ fill: "none", stroke: ink.forecast, strokeWidth: 2, strokeDasharray: "6 4", strokeLinejoin: "round" }} />
    {data.series.map((point, index) => <circle key={point.date} cx={x(offset + index)} cy={y(point.predicted)} r="3" style={{ fill: ink.forecast }}>
      <title>{`${formatLongDay(locale, point.date)}: ${formatTick(point.predicted)} (${formatTick(point.low)}–${formatTick(point.high)})`}</title>
    </circle>)}
  </svg>;
}

/** The forecast block on Reports: reads GET /api/analytics/forecast and lets the owner switch pairs/revenue and 7/14 days. */
export function ForecastPanel() {
  const t = useTranslations("forecast");
  const locale = useLocale() as AppLocale;
  const [target, setTarget] = useState<Target>("CONFIRMED_ORDER_UNITS");
  const [horizon, setHorizon] = useState<Horizon>(14);
  const [load, setLoad] = useState<Load>({ state: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    setLoad({ state: "loading" });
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
  }, [target, horizon]);

  const money = target === "CONFIRMED_ORDER_VALUE";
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
        <nav className="filter-chips" aria-label={t("targetLabel")}>
          {(["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"] as const).map((option) => <button key={option} type="button" className={`filter-chip${option === target ? " filter-chip--active" : ""}`} aria-pressed={option === target} onClick={() => setTarget(option)}>
            {option === "CONFIRMED_ORDER_UNITS" ? t("units") : t("value")}
          </button>)}
        </nav>
        <nav className="filter-chips" aria-label={t("horizonLabel")}>
          {([7, 14] as const).map((option) => <button key={option} type="button" className={`filter-chip${option === horizon ? " filter-chip--active" : ""}`} aria-pressed={option === horizon} onClick={() => setHorizon(option)}>
            {t("days", { count: String(option) })}
          </button>)}
        </nav>
      </div>
      {load.state === "loading" ? <p className="forecast-panel__status" role="status">{t("loading")}</p> : null}
      {load.state === "failed" ? <StateNotice state="known-failure" title={load.notReady ? t("notReady") : t("error")} /> : null}
      {load.state === "done" ? <>
        <p className="forecast-panel__total">
          <strong>{t("total", { count: String(horizon), value: full(load.data.total.predicted) })}</strong>{" "}
          <span>{t("range", { low: full(load.data.total.low), high: full(load.data.total.high) })}</span>
        </p>
        <ForecastChart data={load.data} title={t("title")} description={t("chart")} formatTick={tick} locale={locale} />
        <ul className="forecast-panel__legend" aria-hidden="true">
          <li><span className="forecast-panel__swatch forecast-panel__swatch--actual" />{t("actual")}</li>
          <li><span className="forecast-panel__swatch forecast-panel__swatch--forecast" />{t("predicted")}</li>
          <li><span className="forecast-panel__swatch forecast-panel__swatch--band" />{t("band")}</li>
        </ul>
        <p className="rule-note">{t("from", { day: formatLongDay(locale, load.data.history_through) })}</p>
        <dl className="forecast-panel__model">
          <dt>{t("model.algorithm")}</dt><dd>{load.data.model.algorithm}</dd>
          <dt>{t("model.version")}</dt><dd>{load.data.model.version}</dd>
          <dt>{t("model.trained")}</dt><dd>{formatLongDay(locale, load.data.model.trained_through)}</dd>
          <dt>{t("model.mase")}</dt>
          <dd>{t("model.maseHint", { model: load.data.model.backtest_mase.toFixed(3), baseline: load.data.model.baseline_mase.toFixed(3) })}</dd>
        </dl>
      </> : null}
    </CardContent>
  </Card>;
}
