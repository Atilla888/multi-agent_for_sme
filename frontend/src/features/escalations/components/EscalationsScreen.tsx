import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Icon } from "@/components/ui/Icon";
import { ChannelIcon, EmptyState, StateNotice } from "@/components/ui";
import { formatCount, formatMoney } from "@/features/analytics/format";
import type { AppLocale } from "@/i18n/locales";
import type { EscalationItem, EscalationOrder, EscalationsScreenModel } from "../types";
import { describeWhen } from "./when";
import "@/styles/orders.css";

/** A short preview of the last message, cut at a word boundary. */
function preview(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (flat.length <= 160) return flat;
  const cut = flat.slice(0, 160);
  return `${cut.slice(0, cut.lastIndexOf(" ") > 100 ? cut.lastIndexOf(" ") : 160)}…`;
}

/** "сегодня в 14:20", "вчера в 18:05" or "28 ноября, 13:05". */
function useWhenText(now: Date): (iso: string) => string {
  const t = useTranslations("escalations");
  const locale = useLocale() as AppLocale;
  return (iso) => {
    const when = describeWhen(iso, now, locale);
    return when.day === "date" ? t("when.date", { date: when.date, time: when.time }) : t(`when.${when.day}`, { time: when.time });
  };
}

function EscalationRow({ item, now }: { readonly item: EscalationItem; readonly now: Date }) {
  const t = useTranslations("escalations");
  const whenText = useWhenText(now);
  const meta = [item.channel ? t(`channels.${item.channel}`) : null, item.lastAt ? whenText(item.lastAt) : null].filter(Boolean).join(" · ");
  return <li>
    <div className="overview-attention__row escalation-item">
      {item.channel ? <ChannelIcon channel={item.channel} size={16} /> : null}
      <span className="overview-attention__text">
        <strong>{item.customer ?? t("unnamed")}</strong>
        <span>{meta}</span>
        <span className="escalation-item__preview">{item.lastMessage ? preview(item.lastMessage) : t("noMessages")}</span>
      </span>
      <Link className="button button--primary" href={`/conversations/${encodeURIComponent(item.conversationId)}`}>{t("reply")}</Link>
    </div>
  </li>;
}

function OrderRow({ order, now }: { readonly order: EscalationOrder; readonly now: Date }) {
  const t = useTranslations("escalations");
  const locale = useLocale() as AppLocale;
  const at = useWhenText(now)(order.at);
  return <li>
    <div className="overview-attention__row escalation-item">
      <Icon name="package" size={16} />
      <span className="overview-attention__text">
        <strong>{order.customer ?? t("unnamed")} · {formatMoney(locale, order.total, order.currency)}</strong>
        <span>{order.number ? `${t("orderNumber", { number: order.number })} · ${at}` : t("orderDate", { date: at })}</span>
        {order.items ? <span className="escalation-item__preview">{preview(order.items)}</span> : null}
      </span>
      <Link className="button button--secondary" href={`/orders/${encodeURIComponent(order.id)}`}>{t("openOrder")}</Link>
    </div>
  </li>;
}

/** Needs attention: conversations where a person should answer the customer, and orders waiting for a decision. */
export function EscalationsScreen({ model }: { readonly model: EscalationsScreenModel }) {
  const t = useTranslations("escalations");
  const locale = useLocale() as AppLocale;
  const now = new Date(model.now);
  const source = model.mode === "sample" ? "sample" : undefined;
  if (model.state === "unavailable") return <div className="feature-page"><PageHeader title={t("title")} source={source} /><StateNotice state="dependency-unavailable" title={t("unavailable.title")} description={t("unavailable.description")} /></div>;
  if (!model.items.length && !model.orders.length) return <div className="feature-page"><PageHeader title={t("title")} source={source} /><section className="card"><EmptyState title={t("empty.title")} description={t("empty.description")} /></section></div>;
  return <div className="feature-page">
    <PageHeader title={t("title")} description={t("empty.description")} source={source} />
    {model.items.length ? <section className="card overview-panel" aria-label={t("listLabel")}>
      <h2 className="type-card-title">{t("conversations")} <span className="overview-count">{formatCount(locale, model.items.length)}</span></h2>
      <ul className="overview-attention">{model.items.map((item) => <EscalationRow key={item.conversationId} item={item} now={now} />)}</ul>
    </section> : null}
    {model.orders.length ? <section className="card overview-panel" aria-labelledby="escalations-orders-title">
      <header className="overview-panel__header">
        <h2 className="type-card-title" id="escalations-orders-title">{t("orders")} <span className="overview-count">{formatCount(locale, model.orderCount)}</span></h2>
        {model.orderCount > model.orders.length ? <Link className="context-link" href="/orders?status=NEEDS_ATTENTION">{t("allOrders", { count: model.orderCount })}</Link> : null}
      </header>
      <ul className="overview-attention">{model.orders.map((order) => <OrderRow key={order.id} order={order} now={now} />)}</ul>
    </section> : null}
  </div>;
}
