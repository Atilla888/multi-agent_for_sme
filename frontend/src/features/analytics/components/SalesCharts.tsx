import { useId } from "react";

/** One mark: its axis label ("" hides it), the hover text and the value. */
export interface ChartPoint {
  readonly key: string;
  readonly axisLabel: string;
  readonly tooltip: string;
  readonly value: number;
}

interface ChartFrame {
  readonly points: readonly ChartPoint[];
  readonly title: string;
  readonly description: string;
  /** Formats a value for the y-axis and the direct label on the highest mark. */
  readonly formatTick: (value: number) => string;
  readonly height?: number;
}

const width = 720;
const left = 76;
const right = 12;
const top = 26;
const bottom = 30;

/** A round top for the scale: 0, step, 2·step… with step 1, 2, 2.5 or 5 × 10ⁿ. */
export function niceScale(max: number, tickCount = 4): { readonly top: number; readonly ticks: readonly number[] } {
  if (!(max > 0)) return { top: 1, ticks: [0, 1] };
  const raw = max / tickCount;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  // The smallest round step that needs at most tickCount + 1 intervals, so the top stays close to the data.
  const step = ([1, 2, 2.5, 5, 10].find((candidate) => Math.ceil(max / (candidate * magnitude)) <= tickCount + 1) ?? 10) * magnitude;
  const topValue = Math.ceil(max / step) * step;
  return { top: topValue, ticks: Array.from({ length: Math.round(topValue / step) + 1 }, (_, index) => index * step) };
}

function frame(points: readonly ChartPoint[], height: number) {
  const plotHeight = height - top - bottom;
  const scale = niceScale(Math.max(0, ...points.map((point) => point.value)));
  const slot = (width - left - right) / Math.max(points.length, 1);
  const y = (value: number) => top + plotHeight - (value / scale.top) * plotHeight;
  const maxIndex = points.reduce((best, point, index) => (point.value > (points[best]?.value ?? -1) ? index : best), 0);
  return { plotHeight, scale, slot, y, maxIndex, baseline: top + plotHeight };
}

function Axes({ ticks, y, formatTick, height, points, slot }: { readonly ticks: readonly number[]; readonly y: (value: number) => number; readonly formatTick: (value: number) => string; readonly height: number; readonly points: readonly ChartPoint[]; readonly slot: number }) {
  return <>
    {ticks.map((tick) => <g key={tick}>
      <line x1={left} x2={width - right} y1={y(tick)} y2={y(tick)} className={tick === 0 ? "sales-chart__baseline" : "sales-chart__grid"} style={{ stroke: tick === 0 ? ink.base : ink.grid, strokeWidth: 1, strokeDasharray: tick === 0 ? undefined : "2 4" }} />
      <text x={left - 8} y={y(tick)} dy="0.32em" textAnchor="end" className="sales-chart__tick" style={{ fill: ink.muted, fontSize: 11 }}>{formatTick(tick)}</text>
    </g>)}
    {points.map((point, index) => point.axisLabel
      ? <text key={point.key} x={left + slot * (index + 0.5)} y={height - 10} textAnchor="middle" className="sales-chart__tick" style={{ fill: ink.muted, fontSize: 11 }}>{point.axisLabel}</text>
      : null)}
  </>;
}

/** Inline paint, so the chart looks right even when a browser holds an older stylesheet. */
const ink = {
  accent: "var(--chart-actual, #42648f)",
  grid: "var(--border, #e6e4df)",
  base: "var(--border-strong, #c9c6bf)",
  muted: "var(--foreground-muted, #6b6862)",
  text: "var(--foreground, #1f1e1c)",
  surface: "var(--surface, #ffffff)",
} as const;

/** Keeps a centred direct label inside the plot near its edges. */
function clampLabel(x: number): number { return Math.min(width - right - 34, Math.max(left + 34, x)); }

/** Path of a bar with 4px rounded top corners, sitting on the baseline. */
function barPath(x: number, y: number, barWidth: number, barHeight: number): string {
  const radius = Math.min(4, barWidth / 2, barHeight);
  return `M${x},${y + barHeight}V${y + radius}Q${x},${y} ${x + radius},${y}H${x + barWidth - radius}Q${x + barWidth},${y} ${x + barWidth},${y + radius}V${y + barHeight}Z`;
}

/** Bars over time. Each bar has a hover target the full height of the plot; the highest bar is labelled; a dashed line marks the average. */
export function BarChart({ points, title, description, formatTick, height = 280, average }: ChartFrame & { readonly average?: { readonly value: number } }) {
  const id = useId();
  const { scale, slot, y, maxIndex, baseline, plotHeight } = frame(points, height);
  const barWidth = Math.max(2, Math.min(40, slot - Math.max(2, slot * 0.28)));
  return <svg className="sales-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-title ${id}-desc`}>
    <title id={`${id}-title`}>{title}</title>
    <desc id={`${id}-desc`}>{description}</desc>
    <Axes ticks={scale.ticks} y={y} formatTick={formatTick} height={height} points={points} slot={slot} />
    {points.map((point, index) => {
      const x = left + slot * index + (slot - barWidth) / 2;
      const barHeight = baseline - y(point.value);
      return <g key={point.key} className={`sales-chart__mark${index === maxIndex && point.value > 0 ? " sales-chart__mark--max" : ""}`}>
        <title>{point.tooltip}</title>
        <rect x={left + slot * index} y={top} width={slot} height={plotHeight} className="sales-chart__hit" fill="transparent" />
        {barHeight > 0.5 ? <path d={barPath(x, baseline - barHeight, barWidth, barHeight)} className="sales-chart__bar" style={{ fill: ink.accent, opacity: index === maxIndex ? 1 : 0.6 }} /> : null}
      </g>;
    })}
    {average && average.value > 0 ? <line x1={left} x2={width - right} y1={y(average.value)} y2={y(average.value)} className="sales-chart__average" style={{ stroke: ink.text, strokeWidth: 1, strokeDasharray: "4 4", opacity: 0.45, pointerEvents: "none" }} aria-hidden="true" /> : null}
    {points[maxIndex] && points[maxIndex].value > 0
      ? <text x={clampLabel(left + slot * (maxIndex + 0.5))} y={y(points[maxIndex].value) - 8} textAnchor="middle" className="sales-chart__value" style={{ fill: ink.text, fontSize: 12, fontWeight: 600 }} aria-hidden="true">{formatTick(points[maxIndex].value)}</text>
      : null}
  </svg>;
}

/** A 2px line over time with a light area under it; hovering a period shows its dot and value. */
export function LineChart({ points, title, description, formatTick, height = 220 }: ChartFrame) {
  const id = useId();
  const { scale, slot, y, maxIndex, baseline, plotHeight } = frame(points, height);
  const x = (index: number) => left + slot * (index + 0.5);
  const line = points.map((point, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(point.value).toFixed(1)}`).join("");
  const area = points.length ? `${line}L${x(points.length - 1).toFixed(1)},${baseline}L${x(0).toFixed(1)},${baseline}Z` : "";
  return <svg className="sales-chart sales-chart--line" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={`${id}-title ${id}-desc`}>
    <title id={`${id}-title`}>{title}</title>
    <desc id={`${id}-desc`}>{description}</desc>
    <Axes ticks={scale.ticks} y={y} formatTick={formatTick} height={height} points={points} slot={slot} />
    {points.length > 1 ? <><path d={area} className="sales-chart__area" style={{ fill: ink.accent, opacity: 0.12 }} /><path d={line} className="sales-chart__line" style={{ fill: "none", stroke: ink.accent, strokeWidth: 2, strokeLinejoin: "round", strokeLinecap: "round" }} /></> : null}
    {points.map((point, index) => <g key={point.key} className={`sales-chart__mark${points.length <= 14 || index === maxIndex ? " sales-chart__mark--dot" : ""}`}>
      <title>{point.tooltip}</title>
      <rect x={left + slot * index} y={top} width={slot} height={plotHeight} className="sales-chart__hit" fill="transparent" />
      <circle cx={x(index)} cy={y(point.value)} r="4" className="sales-chart__dot" style={{ fill: ink.accent, stroke: ink.surface, strokeWidth: 2 }} />
    </g>)}
    {points[maxIndex] && points[maxIndex].value > 0
      ? <text x={clampLabel(x(maxIndex))} y={y(points[maxIndex].value) - 10} textAnchor="middle" className="sales-chart__value" style={{ fill: ink.text, fontSize: 12, fontWeight: 600 }} aria-hidden="true">{formatTick(points[maxIndex].value)}</text>
      : null}
  </svg>;
}
