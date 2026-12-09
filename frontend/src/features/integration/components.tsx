import Link from "next/link";
import type { ReactNode } from "react";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { intlLocale } from "@/i18n/locales";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Select,
  StateNotice,
  StatusBadge,
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui";
import { BusinessFactList, EntityToolbar } from "@/features/business";
import { ApiError } from "@/services/api/client";
import type { ProductState } from "@/types/states";
import type {
  AnalyticsRead,
  CustomerRead,
  CustomersRead,
  InventoryRead,
  OrderRead,
  OrdersRead,
  ProductsRead,
} from "./adapters";
import { CreateOrderForm } from "./CreateOrderForm";
import { RealActualCharts } from "./RealActualCharts";
import { conversationState } from "./conversationState";

export { RealConversationsScreen } from "./RealConversationsScreen";

/** Which live screen is shown; picks its translated title ("Analytics" is titled Reports). */
export type ReadScreen = "Products" | "Inventory" | "Customer" | "Customers" | "Order" | "Orders" | "Analytics" | "Inbox";

const channelLabels = { WHATSAPP: "WhatsApp", TELEGRAM: "Telegram", INSTAGRAM: "Instagram", WEB: "Web Chat" } as const;
const orderStateMap: Record<"CREATED" | "CONFIRMED" | "NEEDS_ATTENTION", ProductState> = {
  CONFIRMED: "confirmed",
  CREATED: "pending",
  NEEDS_ATTENTION: "waiting-human",
};

function shortDate(value: string, locale: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return value;
  return date.toLocaleString(locale, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Almaty",
  });
}

export function RealReadFrame({ title, children }: { readonly title: ReadScreen; readonly children: ReactNode }) {
  const t = useTranslations("integration");
  return <div className="feature-page business-screen"><PageHeader title={t(`titles.${title}`)} source="live" />{children}</div>;
}

export function ReadError({ title, error }: { readonly title: ReadScreen; readonly error: unknown }) {
  if (!(error instanceof ApiError)) throw error; // Preserve Next.js redirect signals.
  return <ReadErrorNotice title={title} error={error} />;
}

function ReadErrorNotice({ title, error }: { readonly title: ReadScreen; readonly error: ApiError }) {
  const t = useTranslations("integration");
  const state = error.kind === "unauthenticated" ? "permission-denied" : error.kind === "validation-error" ? "known-failure" : error.kind === "not-found" ? "permission-denied" : error.kind;
  const heading = error.status === 401 ? t("error.sessionEnded") : error.status === 403 ? t("error.noAccess") : error.status === 404 ? t("error.notAvailable") : error.status === 409 ? t("error.changed") : error.status === 422 ? t("error.invalid") : t("error.unavailable");
  return <RealReadFrame title={title}><StateNotice state={state} title={heading} description={t("error.description")} />{error.requestId ? <p className="muted-copy">{t("error.reference", { id: error.requestId })}</p> : null}</RealReadFrame>;
}

function Search({ action, query }: { readonly action: string; readonly query: string }) {
  const t = useTranslations("integration");
  return <form className="integration-read-search" action={action} method="get"><Input id="real-read-query" label={t("search.label")} name="q" defaultValue={query} required maxLength={120} placeholder={t("search.placeholder")} /><Button type="submit">{t("search.submit")}</Button></form>;
}

export function RealProductsScreen({ model }: { readonly model: ProductsRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  const selected = model.selected;
  const cursor = model.products.next_id && model.products.next_name ? new URLSearchParams({ q: model.query, after_id: model.products.next_id, after_name: model.products.next_name }) : null;
  return <RealReadFrame title="Products"><Search action="/products" query={model.query} />
    {!model.products.items.length ? <StateNotice state="valid-empty" title={model.query ? t("products.noMatch") : t("products.start")} description={model.query ? t("products.noMatchDescription") : t("products.startDescription")} /> : <Table scrollLabel={t("titles.Products")} className="responsive-table"><TableCaption className="sr-only">{t("products.caption")}</TableCaption><TableHeader><TableRow><TableHead>{t("columns.product")}</TableHead><TableHead>{t("columns.sku")}</TableHead><TableHead>{t("columns.price")}</TableHead><TableHead>{t("columns.status")}</TableHead><TableHead><span className="sr-only">{common("open")}</span></TableHead></TableRow></TableHeader><TableBody>{model.products.items.map(product => <TableRow key={product.id}><TableCell data-label={t("columns.product")}><strong>{product.name}</strong></TableCell><TableCell data-label={t("columns.sku")} className="cell-id">{product.sku}</TableCell><TableCell data-label={t("columns.price")} className="cell-number">{product.unit_price} {product.currency}</TableCell><TableCell data-label={t("columns.status")}>{product.active ? t("products.active") : t("products.inactive")}<span className="table-cell-note">{t("version", { version: String(product.version) })}</span></TableCell><TableCell data-label=""><Link className="context-link" href={`/products?${new URLSearchParams({ q: model.query, product: product.id })}`}>{common("view")}</Link></TableCell></TableRow>)}</TableBody></Table>}
    {cursor ? <Link className="context-link" href={`/products?${cursor}`}>{common("pagination.next")}</Link> : null}
    {selected ? <Card><CardHeader><CardTitle>{selected.name}</CardTitle></CardHeader><CardContent><BusinessFactList facts={[{ label: t("columns.productId"), value: selected.id }, { label: t("columns.sku"), value: selected.sku }, { label: t("columns.price"), value: `${selected.unit_price} ${selected.currency}` }, { label: t("catalogVersion"), value: String(selected.version) }]} /><Link className="context-link" href={`/inventory?product=${selected.id}`}>{t("products.checkStock")}</Link></CardContent></Card> : null}
  </RealReadFrame>;
}

export function RealInventoryScreen({ model }: { readonly model: InventoryRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  return <RealReadFrame title="Inventory"><Search action="/inventory" query={model.query} />
    {!model.items.length ? <StateNotice state="valid-empty" title={model.query ? t("products.noMatch") : t("inventory.start")} description={t("inventory.description")} /> : <Table scrollLabel={t("titles.Inventory")} className="responsive-table"><TableCaption className="sr-only">{t("inventory.caption")}</TableCaption><TableHeader><TableRow><TableHead>{t("columns.product")}</TableHead><TableHead>{t("columns.inStock")}</TableHead><TableHead>{t("columns.reserved")}</TableHead><TableHead>{t("inventory.lastRecorded")}</TableHead><TableHead><span className="sr-only">{common("open")}</span></TableHead></TableRow></TableHeader><TableBody>{model.items.map(item => <TableRow key={item.id}><TableCell data-label={t("columns.product")}><strong>{model.products.find(product => product.id === item.product_id)?.name}</strong><span className="table-cell-note cell-id">{item.product_id}</span></TableCell><TableCell data-label={t("columns.inStock")} className="quantity-cell">{item.available_quantity}</TableCell><TableCell data-label={t("columns.reserved")} className="cell-number">{item.reserved_quantity}</TableCell><TableCell data-label={t("inventory.lastRecorded")}>{item.observed_at}<span className="table-cell-note">{t("version", { version: String(item.version) })}</span></TableCell><TableCell data-label=""><Link className="context-link" href={`/products?product=${item.product_id}`}>{t("inventory.openProduct")}</Link></TableCell></TableRow>)}</TableBody></Table>}
    <p className="rule-note">{t("inventory.rule")}</p>
  </RealReadFrame>;
}

export function RealCustomersScreen({ model }: { readonly model: CustomersRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  const locale = intlLocale(useLocale());
  return (
    <RealReadFrame title="Customers">
      <section className="card list-card" aria-label={t("customers.listLabel")}>
        <EntityToolbar
          action="/customers"
          query={model.query}
          searchLabel={t("customers.searchLabel")}
          searchPlaceholder={t("customers.searchPlaceholder")}
          status="all"
          statusLabel={t("customers.filterLabel")}
          options={[{ value: "all", label: t("customers.all") }]}
        />
        {model.items.length ? (
          <Table scrollLabel={t("titles.Customers")} className="responsive-table">
            <TableCaption className="sr-only">{t("customers.caption")}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>{t("titles.Customer")}</TableHead>
                <TableHead>{t("customers.contactChannel")}</TableHead>
                <TableHead className="col-secondary">{t("customers.activity")}</TableHead>
                <TableHead className="col-secondary">{t("customers.updated")}</TableHead>
                <TableHead>
                  <span className="sr-only">{common("open")}</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {model.items.map((customer) => (
                <TableRow key={customer.id}>
                  <TableCell data-label={t("titles.Customer")}>
                    <Link className="row-link" href={`/customers/${customer.id}`}>
                      {customer.display_name ?? t("titles.Customer")}
                    </Link>
                    <span className="table-cell-note">{customer.id}</span>
                  </TableCell>
                  <TableCell data-label={t("customers.contactChannel")}>
                    {customer.channel ? channelLabels[customer.channel] : t("customers.direct")}
                    {customer.external_user_id ? <span className="table-cell-note">{customer.external_user_id}</span> : null}
                  </TableCell>
                  <TableCell data-label={t("customers.activity")} className="col-secondary">
                    {t("customers.activitySummary", { conversations: customer.conversation_count, orders: customer.order_count })}
                  </TableCell>
                  <TableCell data-label={t("customers.updated")} className="col-secondary">
                    {shortDate(customer.updated_at, locale)}
                  </TableCell>
                  <TableCell data-label="">
                    <Link className="context-link" href={`/customers/${customer.id}`}>
                      {common("view")}
                    </Link>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <EmptyState
            title={t("customers.emptyTitle")}
            description={model.query ? t("customers.emptySearch") : t("customers.emptyDefault")}
          />
        )}
      </section>
    </RealReadFrame>
  );
}

export function RealCustomerScreen({ model }: { readonly model: CustomerRead }) {
  const t = useTranslations("integration");
  const locale = intlLocale(useLocale());
  const conversations = model.customer.conversations ?? [];
  const orders = model.customer.orders ?? [];
  const channelText = model.customer.channel ? channelLabels[model.customer.channel] : t("customer.notLinked");
  return (
    <RealReadFrame title="Customer">
      <div className="detail-layout">
        <div className="detail-layout__main">
          <Card>
            <CardHeader>
              <CardTitle>{model.customer.display_name ?? t("customer.noName")}</CardTitle>
            </CardHeader>
            <CardContent>
              <BusinessFactList
                facts={[
                  { label: t("columns.customerId"), value: model.customer.id },
                  { label: t("customer.channel"), value: channelText },
                  { label: t("customer.contact"), value: model.customer.external_user_id ?? t("customer.notProvided") },
                  { label: t("customer.recordVersion"), value: String(model.customer.version) },
                ]}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("customer.conversationsTitle", { count: String(conversations.length) })}</CardTitle>
            </CardHeader>
            <CardContent>
              {conversations.length ? (
                <ul className="record-links">
                  {conversations.map((conv) => (
                    <li key={conv.id}>
                      <Link href={`/conversations/${conv.id}`}>
                        <span className="record-links__row">
                          <strong>{conv.channel ? channelLabels[conv.channel] : t("customer.channel")}</strong>
                          <span>
                            <StatusBadge state={conversationState(conv)} /> {conv.last_at ? shortDate(conv.last_at, locale) : shortDate(conv.updated_at, locale)}
                          </span>
                        </span>
                        <span>{conv.last_message ?? t("inbox.noMessages")}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-copy">{t("customer.noConversations")}</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("customer.ordersTitle", { count: String(orders.length) })}</CardTitle>
            </CardHeader>
            <CardContent>
              {orders.length ? (
                <ul className="record-links">
                  {orders.map((ord) => (
                    <li key={ord.id}>
                      <Link href={`/orders/${ord.id}`}>
                        <span className="record-links__row">
                          <strong>
                            {ord.total_amount} {ord.currency}
                          </strong>
                          <span>
                            <StatusBadge state={orderStateMap[ord.status]} /> {shortDate(ord.created_at, locale)}
                          </span>
                        </span>
                        <span>{ord.item_summary || ord.id}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-copy">{t("customer.noOrders")}</p>
              )}
            </CardContent>
          </Card>
        </div>

        <aside className="detail-layout__side">
          <CreateOrderForm customerId={model.customer.id} products={model.customer.products ?? []} />
          <Link className="context-link" href="/customers">{t("customer.back")}</Link>
        </aside>
      </div>
    </RealReadFrame>
  );
}

export function RealOrdersScreen({ model }: { readonly model: OrdersRead }) {
  const t = useTranslations("integration");
  const locale = intlLocale(useLocale());
  const orderFilterOptions = [
    { value: "all", label: t("orders.filters.all") },
    { value: "CONFIRMED", label: t("orders.filters.CONFIRMED") },
    { value: "CREATED", label: t("orders.filters.CREATED") },
    { value: "NEEDS_ATTENTION", label: t("orders.filters.NEEDS_ATTENTION") },
  ] as const;
  return (
    <RealReadFrame title="Orders">
      <section className="card list-card" aria-label={t("orders.listLabel")}>
        <EntityToolbar
          action="/orders"
          query={model.query}
          searchLabel={t("orders.searchLabel")}
          searchPlaceholder={t("orders.searchPlaceholder")}
          status={model.status}
          statusLabel={t("orders.filterLabel")}
          options={orderFilterOptions}
        />
        {model.items.length ? (
          <Table scrollLabel={t("titles.Orders")} className="responsive-table">
            <TableCaption className="sr-only">{t("orders.caption")}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>{t("orders.order")}</TableHead>
                <TableHead>{t("orders.customer")}</TableHead>
                <TableHead className="col-secondary">{t("orders.channel")}</TableHead>
                <TableHead className="col-secondary">{t("orders.items")}</TableHead>
                <TableHead>{t("orders.total")}</TableHead>
                <TableHead>{t("orders.orderStatus")}</TableHead>
                <TableHead>{t("orders.stockReservation")}</TableHead>
                <TableHead className="col-secondary">{t("orders.created")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {model.items.map((order) => (
                <TableRow key={order.id}>
                  <TableCell data-label={t("orders.order")}>
                    <Link className="row-link" href={`/orders/${order.id}`}>
                      {order.id.slice(0, 8)}…
                    </Link>
                    <span className="table-cell-note">{order.id}</span>
                  </TableCell>
                  <TableCell data-label={t("orders.customer")}>
                    <Link className="row-link" href={`/customers/${order.customer_id}`}>
                      {order.customer_name ?? t("orders.customer")}
                    </Link>
                    {order.external_user_id ? <span className="table-cell-note">{order.external_user_id}</span> : null}
                  </TableCell>
                  <TableCell data-label={t("orders.channel")} className="col-secondary">
                    {order.channel ? channelLabels[order.channel] : t("customers.direct")}
                  </TableCell>
                  <TableCell data-label={t("orders.items")} className="col-secondary">
                    {order.item_summary || "—"}
                  </TableCell>
                  <TableCell data-label={t("orders.total")} className="cell-number">
                    {order.total_amount} {order.currency}
                  </TableCell>
                  <TableCell data-label={t("orders.orderStatus")}>
                    <StatusBadge state={orderStateMap[order.status]} />
                  </TableCell>
                  <TableCell data-label={t("orders.stockReservation")}>
                    {order.reserved_quantity} / {order.total_quantity}
                  </TableCell>
                  <TableCell data-label={t("orders.created")} className="col-secondary">
                    {shortDate(order.created_at, locale)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <EmptyState
            title={t("orders.emptyTitle")}
            description={model.query || model.status !== "all" ? t("orders.emptySearch") : t("orders.emptyDefault")}
          />
        )}
      </section>
      <CreateOrderForm products={model.products} />
    </RealReadFrame>
  );
}

export function RealOrderScreen({ model }: { readonly model: OrderRead }) {
  const t = useTranslations("integration");
  const order = model.order;
  return <RealReadFrame title="Order"><StateNotice state="restricted" title={t("order.blocked")} description={t("order.blockedDescription")} /><Card><CardHeader><CardTitle>{t("order.title", { id: order.id })}</CardTitle></CardHeader><CardContent><BusinessFactList facts={[{ label: t("columns.status"), value: order.status }, { label: t("columns.customerId"), value: order.customer_id }, { label: t("order.created"), value: order.created_at, note: t("version", { version: String(order.version) }) }, { label: t("order.deliveryReference"), value: order.delivery_reference ?? t("order.noneYet"), note: t("order.referenceNote") }]} /></CardContent></Card><Table scrollLabel={t("order.items")} className="responsive-table"><TableCaption className="sr-only">{t("order.itemsCaption")}</TableCaption><TableHeader><TableRow><TableHead>{t("columns.productId")}</TableHead><TableHead>{t("order.ordered")}</TableHead><TableHead>{t("columns.reserved")}</TableHead><TableHead>{t("columns.price")}</TableHead></TableRow></TableHeader><TableBody>{order.items.map(item => <TableRow key={item.id}><TableCell data-label={t("columns.productId")} className="cell-id">{item.product_id}</TableCell><TableCell data-label={t("order.ordered")} className="cell-number">{item.quantity}</TableCell><TableCell data-label={t("columns.reserved")} className="cell-number">{item.reserved_quantity}</TableCell><TableCell data-label={t("columns.price")} className="cell-number">{item.unit_price} {order.currency}</TableCell></TableRow>)}</TableBody></Table><div className="related-actions"><Link className="context-link" href={`/customers/${order.customer_id}`}>{t("openCustomer")}</Link><Link className="context-link" href="/orders">{t("order.back")}</Link></div></RealReadFrame>;
}

const day = (date: Date) => date.toISOString().slice(0, 10);
/** The report's end is exclusive; the date picker shows the last day that is included. */
function lastIncludedDay(end: string): string { const instant = Date.parse(end); return Number.isNaN(instant) ? end.slice(0, 10) : day(new Date(instant - 1)); }

/** One-click periods: they fill the same `from` / `to` days the pickers send. */
export function periodPresets(now: Date = new Date()): readonly { readonly key: "last7" | "last30" | "last90" | "thisMonth" | "lastMonth"; readonly from: string; readonly to: string }[] {
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const back = (days: number) => day(new Date(today.getTime() - days * 86_400_000));
  const monthStart = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1));
  const previousStart = new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth() - 1, 1));
  return [
    { key: "last7", from: back(6), to: day(today) },
    { key: "last30", from: back(29), to: day(today) },
    { key: "last90", from: back(89), to: day(today) },
    { key: "thisMonth", from: day(monthStart), to: day(today) },
    { key: "lastMonth", from: day(previousStart), to: day(new Date(monthStart.getTime() - 86_400_000)) },
  ];
}

function PeriodPresets({ granularity, metric }: { readonly granularity: string; readonly metric: string }) {
  const t = useTranslations("integration");
  return <nav className="period-presets" aria-label={t("analytics.presets.label")}><span className="period-presets__label">{t("analytics.presets.label")}</span>{periodPresets().map((preset) => <Link key={preset.key} className="filter-chip" href={`/analytics?${new URLSearchParams({ from: preset.from, to: preset.to, granularity, metric })}`}>{t(`analytics.presets.${preset.key}`)}</Link>)}</nav>;
}

export function RealAnalyticsScreen({ model }: { readonly model: AnalyticsRead }) {
  const t = useTranslations("integration");
  const report = model.report;
  const units = report.target_definition === "CONFIRMED_ORDER_UNITS";
  return <RealReadFrame title="Analytics"><form className="integration-analytics-controls" action="/analytics" method="get"><PeriodPresets granularity={report.granularity} metric={report.target_definition} /><Input id="analytics-start" type="date" label={t("analytics.from")} name="from" defaultValue={model.start.slice(0, 10)} required /><Input id="analytics-end" type="date" label={t("analytics.to")} name="to" defaultValue={lastIncludedDay(model.end)} required /><Select id="real-granularity" label={t("analytics.groupBy")} name="granularity" defaultValue={report.granularity}><option value="DAY">{t("analytics.day")}</option><option value="WEEK">{t("analytics.week")}</option><option value="MONTH">{t("analytics.month")}</option></Select><Select id="real-metric" label={t("analytics.measure")} name="metric" defaultValue={report.target_definition}><option value="CONFIRMED_ORDER_UNITS">{t("analytics.unitsSold")}</option><option value="CONFIRMED_ORDER_VALUE">{t("analytics.orderValue")}</option></Select><Button type="submit">{t("analytics.update")}</Button></form>{report.series.length ? <RealActualCharts report={report} /> : null}<p className="rule-note">{t("analytics.rule", { metric: units ? "units" : "value", cutoff: report.cutoff, asOf: report.as_of })}</p>{report.series.length ? <Table scrollLabel={t("analytics.figures")} className="responsive-table"><TableCaption className="sr-only">{t("analytics.figuresCaption")}</TableCaption><TableHeader><TableRow><TableHead>{t("analytics.period")}</TableHead><TableHead>{t("analytics.currency")}</TableHead><TableHead>{t("analytics.value")}</TableHead></TableRow></TableHeader><TableBody>{report.series.map(point => <TableRow key={`${point.period}-${point.currency}`}><TableCell data-label={t("analytics.period")}>{point.period}</TableCell><TableCell data-label={t("analytics.currency")}>{point.currency}</TableCell><TableCell data-label={t("analytics.value")} className="cell-number">{point.value}</TableCell></TableRow>)}</TableBody></Table> : <StateNotice state="valid-empty" title={t("analytics.empty")} description={t("analytics.emptyDescription")} />}<Link className="context-link" href="/forecasts">{t("analytics.openForecasts")}</Link></RealReadFrame>;
}
