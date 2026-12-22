"use client";

import { useId, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { labelledMarks, markAt, textWidth } from "../chartMath";
import { metrics, type Metric, type TrendView } from "../chartView";
import type { BucketSize } from "../types";
import { ChartAnnouncer, ChartTooltip, phoneWidth, placeAtMark } from "./ChartTooltip";
import { ChartSwitch } from "./ChartSwitch";
import { useChartCursor, useElementWidth } from "./useChartCursor";

const top = 28;
const bottom = 28;
const right = 8;

/** The main chart: sales over the period, by revenue or by items, with an optional comparison with earlier sales. */
export function TrendChart({ view, bucketSize }: { readonly view: TrendView; readonly bucketSize: BucketSize }) {
  const t = useTranslations("analytics");
  const id = useId();
  const [metric, setMetric] = useState<Metric>("revenue");
  const [wantsComparison, setWantsComparison] = useState(false);
  const comparison = wantsComparison ? view.comparison : null;
  const { marks, average, scale: plainScale, comparedScale } = view.metrics[metric];
  const scale = comparison ? comparedScale : plainScale;
  const count = marks.length;

  const left = Math.ceil(Math.max(0, ...scale.ticks.map((tick) => textWidth(tick.label)))) + 12;
  const box = useRef<HTMLDivElement>(null);
  const width = useElementWidth(box, 720);
  const height = width < phoneWidth ? 240 : 280;
  const baseline = height - bottom;
  const slot = (width - left - right) / Math.max(count, 1);
  const cursor = useChartCursor(box, count, (event) => markAt(event.clientX - event.currentTarget.getBoundingClientRect().left, left, slot, count));
  const x = (index: number) => left + slot * (index + 0.5);
  const y = (value: number) => baseline - (value / scale.top) * (baseline - top);

  // The earlier period stands behind as a wider, pale column with a solid cap, so both values stay readable.
  const barWidth = Math.max(2, Math.min(24, slot * (comparison ? 0.5 : 0.68)));
  const earlierWidth = Math.max(barWidth + 2, Math.min(36, slot * 0.86));
  const labelled = labelledMarks(view.labels, slot, view.labelSteps, view.labelAnchor);

  const best = marks.reduce((found, mark, index) => (mark.value > (marks[found]?.value ?? -1) ? index : found), 0);
  const bestMark = marks[best];
  // The label clears every column it spans, including the earlier period's.
  const reach = bestMark ? textWidth(bestMark.short) / 2 + 6 : 0;
  const bestX = Math.min(width - right - reach, Math.max(left + reach, x(best)));
  const underLabel = marks.filter((_, index) => Math.abs(x(index) - bestX) < reach + slot / 2).flatMap((mark) => comparison ? [mark.value, mark.previous ?? 0] : [mark.value]);

  const active = cursor.active;
  const activeTip = active === null ? null : comparison ? marks[active]!.comparedTip : marks[active]!.tip;

  return <Card className="sales-card chart-card">
    <CardHeader>
      <div><CardTitle>{t(`charts.title.${metric}`)} <span className="sales-card__by">{t(`charts.by.${bucketSize}`)}</span></CardTitle><p id={`${id}-hint`} className="sales-card__note">{t("charts.hint")}</p></div>
      <div className="chart-controls">
        {view.comparison ? <button type="button" className="chart-toggle" aria-pressed={wantsComparison} onClick={() => setWantsComparison(!wantsComparison)}><span className="chart-toggle__box" aria-hidden="true" />{t(`charts.compare.${view.comparison}`)}</button> : null}
        <ChartSwitch label={t("charts.metricLabel")} value={metric} onChange={setMetric} options={metrics.map((value) => ({ value, label: t(`metric.${value}`) }))} />
      </div>
    </CardHeader>
    <CardContent>
      <ul className="chart-legend">
        {comparison ? <><li><span className="chart-key chart-key--bar" aria-hidden="true" />{t("charts.current")}</li><li><span className="chart-key chart-key--earlier" aria-hidden="true" />{t(`charts.earlier.${comparison}`)}</li></> : null}
        <li><span className="chart-key chart-key--average" aria-hidden="true" />{t("charts.average", { value: average.text })}</li>
      </ul>
      <div ref={box} className="chart-plot" style={{ height }} tabIndex={0} role="group" aria-label={`${t(`charts.title.${metric}`)} ${t(`charts.by.${bucketSize}`)}`} aria-describedby={`${id}-hint`} {...cursor.handlers}>
        <svg className={`chart-svg${active === null ? "" : " chart-svg--reading"}`} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={t("charts.description", { size: bucketSize })}>
          <clipPath id={`${id}-plot`}><rect x={0} y={0} width={width} height={baseline} /></clipPath>
          {active === null ? null : <rect className="chart-band" x={left + slot * active} y={top - 8} width={slot} height={baseline - top + 8} />}
          {scale.ticks.map((tick) => <g key={tick.value}>
            <line className={tick.value === 0 ? "chart-baseline" : "chart-grid"} x1={left} x2={width - right} y1={y(tick.value)} y2={y(tick.value)} />
            <text className="chart-tick" x={left - 8} y={y(tick.value)} dy="0.32em" textAnchor="end">{tick.label}</text>
          </g>)}
          <g clipPath={`url(#${id}-plot)`}>
            {comparison ? marks.map((mark, index) => mark.previous ? <rect key={view.keys[index]} className="chart-earlier" x={x(index) - earlierWidth / 2} width={earlierWidth} y={y(mark.previous)} height={baseline - y(mark.previous)} /> : null) : null}
            {/* Bars run 4px past the baseline and are clipped there: rounded on top, square at the bottom. */}
            {marks.map((mark, index) => <rect key={view.keys[index]} className={`chart-bar${index === active ? " chart-bar--active" : ""}`} x={x(index) - barWidth / 2} width={barWidth} rx={Math.min(4, barWidth / 2)} y={y(mark.value)} height={baseline - y(mark.value) + 4} />)}
            {comparison ? marks.map((mark, index) => mark.previous ? <rect key={view.keys[index]} className="chart-earlier-cap" x={x(index) - earlierWidth / 2} width={earlierWidth} y={y(mark.previous) - 1} height={2} /> : null) : null}
          </g>
          {average.value > 0 ? <line className="chart-average" x1={left} x2={width - right} y1={y(average.value)} y2={y(average.value)} /> : null}
          {view.labels.map((label, index) => labelled.has(index)
            ? <text key={view.keys[index]} className={`chart-tick${index === active ? " chart-tick--active" : ""}`} x={Math.min(x(index), width - textWidth(label) / 2)} y={height - 8} textAnchor="middle">{label}</text>
            : null)}
          {bestMark && bestMark.value > 0 && active === null ? <text className="chart-value" x={bestX} y={y(Math.max(...underLabel, bestMark.value)) - 8} textAnchor="middle">{bestMark.short}</text> : null}
        </svg>
        {activeTip && active !== null ? <ChartTooltip view={activeTip} place={placeAtMark(x(active), top - 12, Math.max(12, slot / 2 + 4))} /> : null}
        <ChartAnnouncer view={cursor.announced ? activeTip : null} />
      </div>
    </CardContent>
  </Card>;
}
