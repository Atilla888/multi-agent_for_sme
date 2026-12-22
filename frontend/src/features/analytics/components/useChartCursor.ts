"use client";

import { useCallback, useEffect, useState, useSyncExternalStore, type FocusEvent, type KeyboardEvent, type PointerEvent, type RefObject } from "react";
import { markForKey } from "../chartMath";

export interface ChartCursor {
  /** The mark being read, or null. */
  readonly active: number | null;
  /** True when the arrow keys chose the mark, so a screen reader should hear it. */
  readonly announced: boolean;
  /** Spread on the element `box` points to. */
  readonly handlers: {
    readonly onPointerDown: (event: PointerEvent<HTMLDivElement>) => void;
    readonly onPointerMove: (event: PointerEvent<HTMLDivElement>) => void;
    readonly onPointerLeave: (event: PointerEvent<HTMLDivElement>) => void;
    readonly onPointerCancel: () => void;
    readonly onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
    readonly onFocus: (event: FocusEvent<HTMLDivElement>) => void;
    readonly onBlur: () => void;
  };
}

/**
 * One reading cursor for mouse, touch and keyboard. A mouse reads while it is over the chart; a tap or a
 * sideways drag leaves the reading on screen until the next tap elsewhere; arrow keys, Home and End step
 * through the marks and Escape hides it.
 */
export function useChartCursor(box: RefObject<HTMLElement | null>, count: number, locate: (event: PointerEvent<HTMLDivElement>, active: number | null) => number | null): ChartCursor {
  const [cursor, setCursor] = useState<{ readonly index: number | null; readonly announced: boolean }>({ index: null, announced: false });
  // A new period can have fewer marks than the old one.
  const active = cursor.index !== null && cursor.index < count ? cursor.index : null;
  const open = active !== null;

  useEffect(() => {
    if (!open) return;
    const dismiss = (event: globalThis.PointerEvent) => {
      if (event.target instanceof Node && !box.current?.contains(event.target)) setCursor({ index: null, announced: false });
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [box, open]);

  const point = (event: PointerEvent<HTMLDivElement>) => {
    const index = locate(event, active);
    if (index !== active || cursor.announced) setCursor({ index, announced: false });
  };
  const hide = () => setCursor({ index: null, announced: false });

  return {
    active,
    announced: open && cursor.announced,
    handlers: {
      onPointerDown: point,
      onPointerMove: point,
      onPointerLeave: (event) => { if (event.pointerType !== "touch") hide(); },
      onPointerCancel: hide, // The page started scrolling under the finger.
      onKeyDown: (event) => {
        if (event.altKey || event.ctrlKey || event.metaKey) return;
        const next = markForKey(event.key, active, count);
        if (next === undefined) return;
        event.preventDefault();
        setCursor({ index: next, announced: next !== null });
      },
      onFocus: (event) => { if (active === null && count > 0 && event.currentTarget.matches(":focus-visible")) setCursor({ index: count - 1, announced: true }); },
      onBlur: hide,
    },
  };
}

/** The element's width in CSS pixels, so chart text keeps its size on a phone. `fallback` is used in server markup. */
export function useElementWidth(ref: RefObject<HTMLElement | null>, fallback: number): number {
  const subscribe = useCallback((changed: () => void) => {
    if (!ref.current) return () => {};
    const observer = new ResizeObserver(changed);
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref]);
  return useSyncExternalStore(subscribe, () => ref.current?.clientWidth || fallback, () => fallback);
}
