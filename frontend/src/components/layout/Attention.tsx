"use client";

import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const AttentionContext = createContext(0);
const pollMs = 60_000;

/** Reads the total of /api/attention; null when the answer is not usable. */
export function attentionTotal(body: unknown): number | null {
  const total = (body as { total?: unknown } | null)?.total;
  return typeof total === "number" && Number.isSafeInteger(total) && total >= 0 ? total : null;
}

/**
 * How many conversations and orders wait for a person, shared by the sidebar and the phone menu.
 * It is read again when the person opens another screen, when the page is refreshed after an action
 * (`refreshKey` is then a new object), and once a minute while the tab is visible. A failed read
 * keeps the last number.
 */
export function AttentionProvider({ children, refreshKey }: { readonly children: ReactNode; readonly refreshKey?: unknown }) {
  const pathname = usePathname();
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/attention", { cache: "no-store", signal: controller.signal });
        const next = response.ok ? attentionTotal(await response.json()) : null;
        if (next !== null && !controller.signal.aborted) setTotal(next);
      } catch { /* Offline or moved on: keep the last number. */ }
    }
    void load();
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void load(); }, pollMs);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [pathname, refreshKey]);

  return <AttentionContext value={total}>{children}</AttentionContext>;
}

/** What the badge shows: the exact number up to 99, then 99+. */
export function badgeText(count: number): string {
  return count > 99 ? "99+" : String(count);
}

/** Count badge; nothing when nobody waits. The exact number is read out and shown on hover. */
export function AttentionBadge() {
  const t = useTranslations("shell");
  const count = useContext(AttentionContext);
  if (count < 1) return null;
  const label = t("waiting", { count });
  return <span className="nav-count" title={label}><span aria-hidden="true">{badgeText(count)}</span><span className="sr-only">{label}</span></span>;
}

/** For tests and previews: a fixed number without the network. */
export function StaticAttention({ total, children }: { readonly total: number; readonly children: ReactNode }) {
  return <AttentionContext value={total}>{children}</AttentionContext>;
}
