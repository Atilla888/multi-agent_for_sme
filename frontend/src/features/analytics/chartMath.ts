/** Geometry and keyboard rules shared by the Reports charts. Pure, so they are tested without a browser. */

export interface Scale { readonly top: number; readonly ticks: readonly number[] }

/** A round top for the scale: 0, step, 2·step… with step 1, 2, 2.5 or 5 × 10ⁿ. */
export function niceScale(max: number, tickCount = 4): Scale {
  if (!(max > 0)) return { top: 1, ticks: [0, 1] };
  const raw = max / tickCount;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  // The smallest round step that needs at most tickCount + 1 intervals, so the top stays close to the data.
  const step = ([1, 2, 2.5, 5, 10].find((candidate) => Math.ceil(max / (candidate * magnitude)) <= tickCount + 1) ?? 10) * magnitude;
  const topValue = Math.ceil(max / step) * step;
  return { top: topValue, ticks: Array.from({ length: Math.round(topValue / step) + 1 }, (_, index) => index * step) };
}

/** Rough width of 11px axis text; good enough to reserve room for it. */
export function textWidth(text: string): number { return text.length * 6.2; }

/** Which marks get an axis label: every n-th from `anchor`, with the smallest n whose labels do not touch. */
export function labelledMarks(labels: readonly string[], slot: number, steps: readonly number[], anchor: number): ReadonlySet<number> {
  const needed = Math.max(0, ...labels.map(textWidth)) + 10;
  const step = steps.find((candidate) => candidate * slot >= needed) ?? Math.max(steps.at(-1) ?? 1, Math.ceil(needed / Math.max(slot, 0.1)));
  return new Set(labels.flatMap((_, index) => (index - anchor) % step === 0 ? [index] : []));
}

/** The mark whose slot is under x; the ends catch everything outside the plot. Null when there is nothing to pick. */
export function markAt(x: number, left: number, slot: number, count: number): number | null {
  if (count < 1 || !(slot > 0)) return null;
  return Math.min(count - 1, Math.max(0, Math.floor((x - left) / slot)));
}

/** Where a key moves the cursor, or undefined when the chart does not use that key. Null hides the cursor. */
export function markForKey(key: string, active: number | null, count: number): number | null | undefined {
  if (key === "Escape") return active === null ? undefined : null;
  if (count < 1) return undefined;
  const last = count - 1;
  switch (key) {
    case "ArrowRight": case "ArrowDown": return active === null ? 0 : Math.min(last, active + 1);
    case "ArrowLeft": case "ArrowUp": return active === null ? last : Math.max(0, active - 1);
    case "Home": return 0;
    case "End": return last;
    default: return undefined;
  }
}

/** Puts a box beside x: to the right when it fits, else to the left, else on the roomier side, always inside 0…width. */
export function besideMark(x: number, boxWidth: number, width: number, gap = 12): number {
  if (x + gap + boxWidth <= width) return x + gap;
  if (x - gap - boxWidth >= 0) return x - gap - boxWidth;
  return x > width / 2 ? 0 : Math.max(0, width - boxWidth);
}

/** On a phone the reading sits over the chart's heading, so it hides no bars; it slides down when that is off screen. */
export function aboveChart(boxHeight: number, plotTop: number, chartTopOnScreen: number, screenTop = 64): number {
  return Math.min(0, Math.max(plotTop - boxHeight, screenTop - chartTopOnScreen));
}

/** Centres a box on x, kept inside 0…width. */
export function centredOn(x: number, boxWidth: number, width: number): number {
  return Math.max(0, Math.min(width - boxWidth, x - boxWidth / 2));
}

/** Puts a box under a row, or above it when there is no room below. */
export function besideRow(rowTop: number, rowBottom: number, boxHeight: number, height: number, gap = 4): number {
  if (rowBottom + gap + boxHeight <= height || rowTop - gap - boxHeight < 0) return rowBottom + gap;
  return rowTop - gap - boxHeight;
}
