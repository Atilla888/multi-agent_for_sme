"use client";

import { useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { besideRow } from "../chartMath";
import { metrics, type BarRow, type Metric } from "../chartView";
import { ChartAnnouncer, ChartTooltip } from "./ChartTooltip";
import { ChartSwitch } from "./ChartSwitch";
import { useChartCursor } from "./useChartCursor";

function rowUnder(target: EventTarget): number | null {
  const row = target instanceof Element ? target.closest<HTMLElement>("[data-row]") : null;
  return row ? Number(row.dataset.row) : null;
}

/** Horizontal bars, one per row, with the exact figures on hover, tap or arrow keys. */
export function BarRows({ rows, label, ranked = false }: { readonly rows: readonly BarRow[]; readonly label: string; readonly ranked?: boolean }) {
  // A touch drag keeps its first target, so look up what is under the finger instead.
  const box = useRef<HTMLDivElement>(null);
  const cursor = useChartCursor(box, rows.length, (event, current) => rowUnder(event.pointerType === "touch" ? document.elementFromPoint(event.clientX, event.clientY) ?? event.target : event.target) ?? current);
  const active = cursor.active;
  const tip = active === null ? null : rows[active]!.tip;
  return <div ref={box} className="chart-rows-box" tabIndex={0} role="group" aria-label={label} {...cursor.handlers}>
    <ol className={`chart-rows${ranked ? " chart-rows--ranked" : ""}${active === null ? "" : " chart-rows--reading"}`}>
      {rows.map((row, index) => <li key={row.key} data-row={index} className={`chart-row${index === active ? " chart-row--active" : ""}`}>
        {ranked ? <span className="chart-row__rank" aria-hidden="true">{index + 1}</span> : null}
        <span className="chart-row__name"><span>{row.name}</span>{row.badge ? <span className="sales-badge">{row.badge}</span> : null}</span>
        <span className="chart-row__track" aria-hidden="true"><span className="chart-row__bar" style={{ width: `${row.ratio * 100}%` }} /></span>
        <span className="chart-row__figures"><strong>{row.value}</strong>{row.note ? <span>{row.note}</span> : null}</span>
      </li>)}
    </ol>
    {tip ? <ChartTooltip view={tip} place={({ tipWidth, tipHeight, width, height, box: list }) => {
      const row = list.querySelector<HTMLElement>(`[data-row="${active}"]`);
      const track = row?.querySelector<HTMLElement>(".chart-row__track");
      if (!row || !track) return { x: 0, y: 0 };
      const x = track.getBoundingClientRect().left - list.getBoundingClientRect().left;
      return { x: Math.max(0, Math.min(x, width - tipWidth)), y: besideRow(row.offsetTop, row.offsetTop + row.offsetHeight, tipHeight, height) };
    }} /> : null}
    <ChartAnnouncer view={cursor.announced ? tip : null} />
  </div>;
}

/** The best-selling models of the period, ordered by revenue or by items sold. */
export function TopModels({ rows, available }: { readonly rows: Readonly<Record<Metric, readonly BarRow[]>>; readonly available: boolean }) {
  const t = useTranslations("analytics");
  const [metric, setMetric] = useState<Metric>("revenue");
  return <Card className="sales-card">
    <CardHeader>
      <div><CardTitle>{t("models.title")}</CardTitle><p className="sales-card__note">{t("models.note")}</p></div>
      {rows.revenue.length ? <ChartSwitch label={t("models.sortLabel")} value={metric} onChange={setMetric} options={metrics.map((value) => ({ value, label: t(`models.sort.${value}`) }))} /> : null}
    </CardHeader>
    <CardContent>
      {!available ? <p className="sales-card__note">{t("models.unavailable")}</p>
        : !rows.revenue.length ? <p className="sales-card__note">{t("models.empty")}</p>
          : <BarRows rows={rows[metric]} label={t("models.title")} ranked />}
    </CardContent>
  </Card>;
}
