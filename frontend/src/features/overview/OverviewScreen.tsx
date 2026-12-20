import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Badge } from "@/components/ui/Badge";
import { ChannelIcon } from "@/components/ui/ChannelIcon";
import { Icon } from "@/components/ui/Icon";
import { formatCount, formatLongDay, formatMoney } from "@/features/analytics/format";
import { intlLocale, type AppLocale } from "@/i18n/locales";
import { setupDone, type HomeModel } from "./overview";

/** Home: first the setup steps (until all are done), then what needs the owner, sales, and the latest orders. */
export function OverviewScreen({ model }: { readonly model: HomeModel }) {
  const t = useTranslations("overview");
  const locale = useLocale() as AppLocale;
  const when = (value: string) => new Intl.DateTimeFormat(intlLocale(locale), { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
  const { setup } = model;
  const steps = [
    { key: "products", done: setup.products > 0, href: "/documents", text: setup.products > 0 ? t("setup.products.done", { products: formatCount(locale, setup.products), inStock: formatCount(locale, setup.inStock) }) : null },
    { key: "rules", done: setup.answered >= setup.questions, href: "/documents#rules", text: t("setup.rules.done", { answered: String(setup.answered), questions: String(setup.questions) }) },
    { key: "channel", done: setup.channelWorks, href: "/integrations", text: setup.channelWorks ? t("setup.channel.done") : t("setup.channel.todo") },
  ] as const;
  return (
    <div className="page-stack overview">
      <PageHeader title={t("title")} source={model.source} />

      {setupDone(setup) ? <p className="overview-ready"><Icon name="check" size={16} /> {t("setup.ready")}</p> : (
        <section className="card overview-panel" aria-labelledby="overview-setup-title">
          <h2 className="type-card-title" id="overview-setup-title">{t("setup.title")}</h2>
          <ol className="overview-steps">
            {steps.map((step, index) => (
              <li key={step.key} className={step.done ? "overview-step overview-step--done" : "overview-step"}>
                <span className="overview-step__mark" aria-hidden="true">{step.done ? <Icon name="check" size={14} /> : index + 1}</span>
                <span className="overview-step__text">
                  <strong>{t(`setup.${step.key}.title`)}</strong>
                  {step.text ? <span>{step.text}</span> : null}
                </span>
                {!step.done ? <Link className="button button--secondary" href={step.href}>{t(`setup.${step.key}.action`)}</Link> : null}
              </li>
            ))}
          </ol>
        </section>
      )}

      <section className="card overview-panel" aria-labelledby="overview-attention-title">
        <header className="overview-panel__header">
          <h2 className="type-card-title" id="overview-attention-title">{t("attention.title")} {model.attention.length ? <span className="overview-count">{model.attention.length}</span> : null}</h2>
          <Link className="context-link" href="/escalations">{t("attention.openAll")}</Link>
        </header>
        {model.attention.length ? (
          <ul className="overview-attention">
            {model.attention.map((item) => (
              <li key={item.id}>
                <Link className="overview-attention__row" href={`/conversations/${item.id}`}>
                  {item.channel ? <ChannelIcon channel={item.channel} size={14} /> : null}
                  <span className="overview-attention__text">
                    <strong>{item.customer ?? t("attention.customer")}</strong>
                    <span>{[item.lastMessage ?? t("attention.noText"), item.at ? when(item.at) : null].filter(Boolean).join(" · ")}</span>
                  </span>
                  <Icon name="chevronRight" size={14} />
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className="overview-empty">{t("attention.empty")}</p>}
      </section>

      <section className="card overview-panel" aria-labelledby="overview-sales-title">
        <header className="overview-panel__header">
          <h2 className="type-card-title" id="overview-sales-title">{t("sales.title")}</h2>
          <Link className="context-link" href="/analytics">{t("sales.open")}</Link>
        </header>
        {model.sales ? <>
          <p className="overview-period">{t("sales.period", { from: formatLongDay(locale, model.sales.from), to: formatLongDay(locale, model.sales.to) })}</p>
          <dl className="overview-figures">
            <div><dt>{t("sales.revenue")}</dt><dd>{formatMoney(locale, model.sales.revenue, model.sales.currency)}</dd></div>
            <div><dt>{t("sales.units")}</dt><dd>{formatCount(locale, model.sales.units)}</dd></div>
          </dl>
        </> : <p className="overview-empty">{t("sales.empty")}</p>}
      </section>

      <section className="card overview-panel" aria-labelledby="overview-orders-title">
        <header className="overview-panel__header">
          <h2 className="type-card-title" id="overview-orders-title">{t("orders.title")}</h2>
          <Link className="context-link" href="/orders">{t("orders.viewAll")}</Link>
        </header>
        {model.recentOrders.length ? (
          <ul className="overview-attention">
            {model.recentOrders.map((order) => (
              <li key={order.id}>
                <Link className="overview-attention__row" href={`/orders/${order.id}`}>
                  <span className="overview-attention__text">
                    <strong>{order.customer ?? t("orders.noCustomer")} · {formatMoney(locale, order.total, order.currency)}</strong>
                    <span>{[when(order.at), order.items].filter(Boolean).join(" · ")}</span>
                  </span>
                  <Badge tone={order.status === "NEEDS_ATTENTION" ? "warning" : "neutral"}>{t(`status.${order.status}`)}</Badge>
                  <Icon name="chevronRight" size={14} />
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className="overview-empty">{t("orders.empty")}</p>}
      </section>
    </div>
  );
}
