import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { ChannelIcon, EmptyState, StateNotice } from "@/components/ui";
import type { AppLocale } from "@/i18n/locales";
import type { EscalationItem, EscalationsScreenModel } from "../types";
import { describeWhen } from "./when";

/** A short preview of the last message, cut at a word boundary. */
function preview(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (flat.length <= 160) return flat;
  const cut = flat.slice(0, 160);
  return `${cut.slice(0, cut.lastIndexOf(" ") > 100 ? cut.lastIndexOf(" ") : 160)}…`;
}

function EscalationRow({ item, now }: { readonly item: EscalationItem; readonly now: Date }) {
  const t = useTranslations("escalations");
  const locale = useLocale() as AppLocale;
  const when = item.lastAt ? describeWhen(item.lastAt, now, locale) : null;
  const whenText = when ? (when.day === "date" ? t("when.date", { date: when.date, time: when.time }) : t(`when.${when.day}`, { time: when.time })) : null;
  const meta = [item.channel ? t(`channels.${item.channel}`) : null, whenText].filter(Boolean).join(" · ");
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

/** Needs attention: conversations where the assistant stopped and a person should answer the customer. */
export function EscalationsScreen({ model }: { readonly model: EscalationsScreenModel }) {
  const t = useTranslations("escalations");
  const now = new Date(model.now);
  const source = model.mode === "sample" ? "sample" : undefined;
  if (model.state === "unavailable") return <div className="feature-page"><PageHeader title={t("title")} source={source} /><StateNotice state="dependency-unavailable" title={t("unavailable.title")} description={t("unavailable.description")} /></div>;
  if (!model.items.length) return <div className="feature-page"><PageHeader title={t("title")} source={source} /><section className="card"><EmptyState title={t("empty.title")} description={t("empty.description")} /></section></div>;
  return <div className="feature-page">
    <PageHeader title={t("title")} description={t("empty.description")} source={source} />
    <section className="card overview-panel" aria-label={t("listLabel")}>
      <ul className="overview-attention">{model.items.map((item) => <EscalationRow key={item.conversationId} item={item} now={now} />)}</ul>
    </section>
  </div>;
}
