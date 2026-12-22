"use client";

import { useLayoutEffect, useRef } from "react";
import { aboveChart, besideMark, centredOn } from "../chartMath";
import type { DeltaView, TooltipView } from "../chartView";

const arrows = { up: "↑", down: "↓", flat: "→" } as const;

function Delta({ delta, label }: { readonly delta: DeltaView; readonly label: string }) {
  return <p className={`chart-tip__delta chart-tip__delta--${delta.direction}`}><span aria-hidden="true">{arrows[delta.direction]}</span><strong>{delta.text}</strong><span>{label}</span></p>;
}

/** The same reading as one sentence for screen readers. */
export function tooltipText(view: TooltipView): string {
  return [view.title, ...view.rows.map((row) => `${row.label}: ${row.value}`), ...view.deltas.map((item) => `${item.delta.text} ${item.label}`)].join("; ");
}

export interface TipPlace { readonly tipWidth: number; readonly tipHeight: number; readonly width: number; readonly height: number; readonly box: HTMLElement }

/** Narrower than this, a chart has no room for the reading beside a mark. */
export const phoneWidth = 480;

/** Beside the mark on a wide chart, over the chart's heading on a phone. `plotTop` is where the marks begin. */
export function placeAtMark(x: number, plotTop: number, gap = 12): (sizes: TipPlace) => { readonly x: number; readonly y: number } {
  return ({ tipWidth, tipHeight, width, box }) => width < phoneWidth
    ? { x: centredOn(x, tipWidth, width), y: aboveChart(tipHeight, plotTop, box.getBoundingClientRect().top) }
    : { x: besideMark(x, tipWidth, width, gap), y: 0 };
}

/** The floating reading beside a mark. `place` gets the measured sizes and returns the top-left corner. */
export function ChartTooltip({ view, place }: { readonly view: TooltipView; readonly place: (sizes: TipPlace) => { readonly x: number; readonly y: number } }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const tip = ref.current;
    const box = tip?.parentElement;
    if (!tip || !box) return;
    const { x, y } = place({ tipWidth: tip.offsetWidth, tipHeight: tip.offsetHeight, width: box.clientWidth, height: box.clientHeight, box });
    const first = !tip.dataset.placed;
    if (first) tip.style.transition = "none"; // Appear in place; glide only between marks.
    tip.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    if (first) {
      void tip.offsetWidth;
      tip.style.transition = "";
      tip.dataset.placed = "true";
    }
  });
  return <div ref={ref} className="chart-tip" aria-hidden="true">
    <p className="chart-tip__title">{view.title}</p>
    {view.rows.map((row) => <p key={row.label} className="chart-tip__row"><span className={`chart-key chart-key--${row.tone ?? "none"}`} /><strong>{row.value}</strong><span>{row.label}</span></p>)}
    {view.deltas.length ? <div className="chart-tip__deltas">{view.deltas.map((item) => <Delta key={item.label} delta={item.delta} label={item.label} />)}</div> : null}
  </div>;
}

/** Speaks the reading, but only when the keyboard moved it. */
export function ChartAnnouncer({ view }: { readonly view: TooltipView | null }) {
  return <p className="sr-only" role="status">{view ? tooltipText(view) : ""}</p>;
}
