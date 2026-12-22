"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Button, StateNotice } from "@/components/ui";
import type { OrderDto } from "@/services/api/reads";
import type { ProductState } from "@/types/states";
import { ChannelNotConnected } from "./ChannelNotConnected";
import { awaitsDecision, shortLines } from "./orderStock";

const refusals = ["INSUFFICIENT_INVENTORY", "STALE_STATE", "POLICY_REJECTED"] as const;
type Result = "confirmed" | "cancelled" | (typeof refusals)[number] | "noChat" | "failed" | "unreachable";
const resultState: Record<Result, ProductState> = {
  confirmed: "confirmed", cancelled: "success", INSUFFICIENT_INVENTORY: "known-failure", STALE_STATE: "stale-conflict",
  POLICY_REJECTED: "stale-conflict", noChat: "known-failure", failed: "known-failure", unreachable: "outcome-unknown",
};

/** What a person can do with an order: confirm it, write to the customer, or cancel it after a second question. */
export function OrderActions({ order }: { readonly order: OrderDto }) {
  const t = useTranslations("integration");
  const router = useRouter();
  const [busy, setBusy] = useState<"confirm" | "cancel" | "write" | null>(null);
  const [asking, setAsking] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const open = awaitsDecision(order);
  const short = shortLines(order).length > 0;

  async function settle(action: "confirm" | "cancel") {
    if (busy) return;
    setBusy(action);
    setResult(null);
    try {
      const response = await fetch(`/api/orders/${encodeURIComponent(order.id)}/${action}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version: order.version }) });
      if (response.ok) setResult(action === "confirm" ? "confirmed" : "cancelled");
      else {
        const code = ((await response.json().catch(() => null)) as { code?: unknown } | null)?.code;
        // A 5xx may arrive after the server has already written, so it is not reported as "nothing changed".
        setResult(refusals.find((refusal) => refusal === code) ?? (response.status >= 500 ? "unreachable" : "failed"));
      }
      setAsking(false);
      router.refresh();
    } catch {
      setAsking(false);
      setResult("unreachable");
    } finally {
      setBusy(null);
    }
  }

  async function write() {
    if (busy) return;
    setBusy("write");
    setResult(null);
    try {
      const response = await fetch(`/api/customers/${encodeURIComponent(order.customer_id)}/conversation`, { method: "POST" });
      const conversation = response.ok ? ((await response.json()) as { id?: unknown }) : null;
      if (typeof conversation?.id === "string") {
        router.push(`/conversations/${encodeURIComponent(conversation.id)}?${new URLSearchParams({ order: order.id })}`);
        return; // Keep the button busy until the chat replaces this page.
      }
      setResult("noChat");
    } catch {
      setResult("noChat");
    }
    setBusy(null);
  }

  return <section className="card order-actions" aria-label={open ? t("columns.status") : t("order.write.title")}>
    {result ? <StateNotice state={resultState[result]} title={t(`order.result.${result}`)} description="" /> : null}
    {open ? <StateNotice state={short ? "waiting-human" : "confirmed"} title={short ? t("order.decide.shortTitle") : t("order.decide.readyTitle")} description={short ? t("order.decide.shortDescription") : t("order.decide.readyDescription")} /> : null}
    {asking && open ? <div className="order-actions__question" role="group" aria-labelledby="order-cancel-question">
      <p id="order-cancel-question">{t("order.decide.cancelQuestion")}</p>
      <div className="order-actions__buttons">
        <Button variant="destructive" loading={busy === "cancel"} loadingLabel={t("order.decide.cancelling")} onClick={() => void settle("cancel")}>{t("order.decide.cancelYes")}</Button>
        <Button variant="secondary" autoFocus disabled={busy !== null} onClick={() => setAsking(false)}>{t("order.decide.cancelNo")}</Button>
      </div>
    </div> : <div className="order-actions__buttons">
      {open ? <Button disabled={short || busy !== null} loading={busy === "confirm"} loadingLabel={t("order.decide.confirming")} onClick={() => void settle("confirm")}>{t("order.decide.confirm")}</Button> : null}
      {order.channel ? <Button variant="secondary" disabled={busy !== null} loading={busy === "write"} loadingLabel={t("order.write.opening")} onClick={() => void write()}>{t("order.write.button")}</Button> : null}
      {open ? <Button variant="ghost" disabled={busy !== null} onClick={() => { setResult(null); setAsking(true); }}>{t("order.decide.cancel")}</Button> : null}
    </div>}
    {!order.channel ? <p className="muted-copy">{t("order.write.none")}</p> : order.channel_connected === false ? <ChannelNotConnected channel={order.channel} /> : null}
  </section>;
}
