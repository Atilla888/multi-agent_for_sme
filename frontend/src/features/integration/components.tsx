import Link from "next/link";
import type { ReactNode } from "react";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import type { AppLocale } from "@/i18n/locales";
import { formatCount, formatMoney } from "@/features/analytics/format";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  StateNotice,
  StatusBadge,
  StatusIcon,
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
import { statePresentation, type ProductState } from "@/types/states";
import type {
  CustomerRead,
  CustomersRead,
  InventoryRead,
  OrderRead,
  OrdersRead,
  ProductsRead,
} from "./adapters";
import { CreateOrderForm } from "./CreateOrderForm";
import { conversationState } from "./conversationState";
import { formatDay, formatDayTime, formatShortDayTime } from "./format";

export { RealConversationsScreen } from "./RealConversationsScreen";

/** Which live screen is shown; picks its translated title ("Analytics" is titled Reports). */
export type ReadScreen = "Products" | "Inventory" | "Customer" | "Customers" | "Order" | "Orders" | "Analytics" | "Inbox" | "Documents";

const channelLabels = { WHATSAPP: "WhatsApp", TELEGRAM: "Telegram", INSTAGRAM: "Instagram", WEB: "Web Chat" } as const;
type OrderStatus = "CREATED" | "CONFIRMED" | "NEEDS_ATTENTION";
const orderStateMap: Record<OrderStatus, ProductState> = {
  CONFIRMED: "confirmed",
  CREATED: "pending",
  NEEDS_ATTENTION: "waiting-human",
};

/** The order's status as a coloured mark with the same word the status filter uses. */
function OrderStatusMark({ status }: { readonly status: OrderStatus }) {
  const t = useTranslations("integration");
  const state = orderStateMap[status];
  return <span className={`status-badge status-badge--${statePresentation[state].tone}`}><span className="status-badge__marker" aria-hidden="true"><StatusIcon state={state} /></span><span>{t(`orders.filters.${status}`)}</span></span>;
}

/** Previous / next page links for a server-paged list; nothing when everything fits on one page. */
function PageLinks({ action, params, page, hasMore }: { readonly action: string; readonly params: Record<string, string>; readonly page: number; readonly hasMore: boolean }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  if (page <= 1 && !hasMore) return null;
  const href = (target: number) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value));
    if (target > 1) query.set("page", String(target));
    const search = query.toString();
    return search ? `${action}?${search}` : action;
  };
  return <footer className="list-card__footer"><span>{t("pageOf", { page: String(page) })}</span><nav className="list-card__pager" aria-label={common("pagination.label")}>
    {page > 1 ? <Link className="button button--secondary" href={href(page - 1)}>{common("pagination.previous")}</Link> : null}
    {hasMore ? <Link className="button button--secondary" href={href(page + 1)}>{common("pagination.next")}</Link> : null}
  </nav></footer>;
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
  const missing = error.status === 404 || error.status === 422;
  const heading = error.status === 401 ? t("error.sessionEnded") : error.status === 403 ? t("error.noAccess") : missing ? t("error.notFound") : error.status === 409 ? t("error.changed") : t("error.unavailable");
  return <RealReadFrame title={title}><StateNotice state={state} title={heading} description={missing ? t("error.notFoundDescription") : t("error.retryDescription")} />{error.requestId ? <p className="muted-copy">{t("error.reference", { id: error.requestId })}</p> : null}</RealReadFrame>;
}

function Search({ action, query }: { readonly action: string; readonly query: string }) {
  const t = useTranslations("integration");
  return <form className="integration-read-search" action={action} method="get"><Input id="real-read-query" label={t("search.label")} name="q" defaultValue={query} required maxLength={120} placeholder={t("search.placeholder")} /><Button type="submit">{t("search.submit")}</Button></form>;
}

/** "20" in stock, or a muted "Out of stock" when nothing is left. */
function StockCount({ value }: { readonly value: string }) {
  const t = useTranslations("integration");
  const locale = useLocale() as AppLocale;
  const amount = Number(value);
  return amount > 0 ? <>{formatCount(locale, amount)}</> : <span className="muted-copy">{t("inventory.outOfStock")}</span>;
}

export function RealProductsScreen({ model }: { readonly model: ProductsRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  const locale = useLocale() as AppLocale;
  const price = (value: string, currency: string) => formatMoney(locale, Number(value), currency);
  const selected = model.selected;
  const stock = model.stock ?? null;
  const cursor = model.products.next_id && model.products.next_name ? new URLSearchParams({ q: model.query, after_id: model.products.next_id, after_name: model.products.next_name }) : null;
  const stockFact = stock ? [{ label: t("columns.inStock"), value: Number(stock.available_quantity) > 0 ? t("products.pairs", { count: formatCount(locale, Number(stock.available_quantity)) }) : t("inventory.outOfStock") }] : [];
  return <RealReadFrame title="Products"><Search action="/products" query={model.query} />
    {selected ? <Card><CardHeader><CardTitle><span id="product">{selected.name}</span></CardTitle></CardHeader><CardContent><BusinessFactList facts={[{ label: t("columns.price"), value: price(selected.unit_price, selected.currency) }, ...stockFact]} /><div className="related-actions"><Link className="context-link" href={`/inventory?product=${selected.id}`}>{t("products.checkStock")}</Link>{model.query ? <Link className="context-link" href={`/products?${new URLSearchParams({ q: model.query })}`}>{t("products.close")}</Link> : null}</div></CardContent></Card> : null}
    {!model.products.items.length ? (selected ? null : <StateNotice state="valid-empty" title={model.query ? t("products.noMatch") : t("products.start")} description={model.query ? t("products.noMatchDescription") : t("products.startDescription")} />) : <Table scrollLabel={t("titles.Products")} className="responsive-table"><TableCaption className="sr-only">{t("products.caption")}</TableCaption><TableHeader><TableRow><TableHead>{t("columns.product")}</TableHead><TableHead className="cell-number">{t("columns.price")}</TableHead><TableHead>{t("columns.status")}</TableHead><TableHead><span className="sr-only">{common("open")}</span></TableHead></TableRow></TableHeader><TableBody>{model.products.items.map(product => <TableRow key={product.id}><TableCell data-label={t("columns.product")}><strong>{product.name}</strong></TableCell><TableCell data-label={t("columns.price")} className="cell-number">{price(product.unit_price, product.currency)}</TableCell><TableCell data-label={t("columns.status")}>{product.active ? t("products.active") : t("products.inactive")}</TableCell><TableCell data-label=""><Link className="context-link" href={`/products?${new URLSearchParams({ q: model.query, product: product.id })}#product`}>{common("view")}</Link></TableCell></TableRow>)}</TableBody></Table>}
    {cursor ? <Link className="context-link" href={`/products?${cursor}`}>{common("pagination.next")}</Link> : null}
  </RealReadFrame>;
}

export function RealInventoryScreen({ model }: { readonly model: InventoryRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  const locale = useLocale() as AppLocale;
  const count = (value: string) => formatCount(locale, Number(value));
  const next = model.next ? new URLSearchParams({ q: model.query, after_id: model.next.id, after_name: model.next.name }) : null;
  return <RealReadFrame title="Inventory"><Search action="/inventory" query={model.query} />
    {!model.items.length ? <StateNotice state="valid-empty" title={model.query ? t("products.noMatch") : t("inventory.start")} description={model.query ? t("products.noMatchDescription") : t("inventory.startDescription")} /> : <><Table scrollLabel={t("titles.Inventory")} className="responsive-table"><TableCaption className="sr-only">{t("inventory.caption")}</TableCaption><TableHeader><TableRow><TableHead>{t("columns.product")}</TableHead><TableHead>{t("columns.inStock")}</TableHead><TableHead className="cell-number">{t("columns.reserved")}</TableHead><TableHead>{t("inventory.lastRecorded")}</TableHead><TableHead><span className="sr-only">{common("open")}</span></TableHead></TableRow></TableHeader><TableBody>{model.items.map(item => <TableRow key={item.id}><TableCell data-label={t("columns.product")}><strong>{model.products.find(product => product.id === item.product_id)?.name}</strong></TableCell><TableCell data-label={t("columns.inStock")} className="quantity-cell"><StockCount value={item.available_quantity} /></TableCell><TableCell data-label={t("columns.reserved")} className="cell-number">{count(item.reserved_quantity)}</TableCell><TableCell data-label={t("inventory.lastRecorded")}>{formatDayTime(locale, item.observed_at)}</TableCell><TableCell data-label=""><Link className="context-link" href={`/products?product=${item.product_id}#product`}>{t("inventory.openProduct")}</Link></TableCell></TableRow>)}</TableBody></Table>
      {next ? <Link className="context-link" href={`/inventory?${next}`}>{t("inventory.more")}</Link> : null}
      <p className="rule-note">{t("inventory.rule")}</p></>}
  </RealReadFrame>;
}

export function RealCustomersScreen({ model }: { readonly model: CustomersRead }) {
  const t = useTranslations("integration");
  const common = useTranslations("common");
  const locale = useLocale() as AppLocale;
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
                <TableHead>{t("customers.orders")}</TableHead>
                <TableHead className="col-secondary">{t("customers.contactChannel")}</TableHead>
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
                      {customer.display_name ?? t("customer.noName")}
                    </Link>
                  </TableCell>
                  <TableCell data-label={t("customers.orders")}>
                    {t("customers.orderCount", { count: customer.order_count })}
                    {customer.conversation_count ? <span className="table-cell-note">{t("customers.conversationCount", { count: customer.conversation_count })}</span> : null}
                  </TableCell>
                  <TableCell data-label={t("customers.contactChannel")} className="col-secondary">
                    {customer.channel ? channelLabels[customer.channel] : "—"}
                  </TableCell>
                  <TableCell data-label={t("customers.updated")} className="col-secondary">
                    {formatDay(locale, customer.updated_at)}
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
        <PageLinks action="/customers" params={{ q: model.query }} page={model.page ?? 1} hasMore={model.hasMore ?? false} />
      </section>
    </RealReadFrame>
  );
}

export function RealCustomerScreen({ model }: { readonly model: CustomerRead }) {
  const t = useTranslations("integration");
  const locale = useLocale() as AppLocale;
  const conversations = model.customer.conversations ?? [];
  const orders = model.customer.orders ?? [];
  // Only rows that say something: no "Not provided" / "Not linked" placeholders.
  const facts = [
    ...(model.customer.channel ? [{ label: t("customer.channel"), value: channelLabels[model.customer.channel] }] : []),
    ...(model.customer.external_user_id ? [{ label: t("customer.contact"), value: model.customer.external_user_id }] : []),
  ];
  return (
    <RealReadFrame title="Customer">
      <div className="detail-layout">
        <div className="detail-layout__main">
          <Card>
            <CardHeader>
              <CardTitle>{model.customer.display_name ?? t("customer.noName")}</CardTitle>
            </CardHeader>
            {facts.length ? <CardContent><BusinessFactList facts={facts} /></CardContent> : null}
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
                            <StatusBadge state={conversationState(conv)} /> {formatShortDayTime(locale, conv.last_at ?? conv.updated_at)}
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
                          <strong>{formatMoney(locale, Number(ord.total_amount), ord.currency)}</strong>
                          <span>
                            <OrderStatusMark status={ord.status} /> {formatDay(locale, ord.created_at)}
                          </span>
                        </span>
                        {ord.item_summary ? <span>{ord.item_summary}</span> : null}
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
          <CreateOrderForm customerId={model.customer.id} />
          <Link className="context-link" href="/customers">{t("customer.back")}</Link>
        </aside>
      </div>
    </RealReadFrame>
  );
}

export function RealOrdersScreen({ model }: { readonly model: OrdersRead }) {
  const t = useTranslations("integration");
  const locale = useLocale() as AppLocale;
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
                <TableHead>{t("orders.date")}</TableHead>
                <TableHead>{t("orders.customer")}</TableHead>
                <TableHead className="col-secondary">{t("orders.items")}</TableHead>
                <TableHead className="cell-number">{t("orders.total")}</TableHead>
                <TableHead>{t("orders.orderStatus")}</TableHead>
                <TableHead className="col-secondary">{t("orders.channel")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {model.items.map((order) => (
                <TableRow key={order.id}>
                  <TableCell data-label={t("orders.date")}>
                    <Link className="row-link" href={`/orders/${order.id}`}>
                      {formatDayTime(locale, order.created_at)}
                    </Link>
                    {order.delivery_reference ? <span className="table-cell-note">{t("orders.number", { number: order.delivery_reference })}</span> : null}
                  </TableCell>
                  <TableCell data-label={t("orders.customer")}>
                    <Link className="row-link" href={`/customers/${order.customer_id}`}>
                      {order.customer_name ?? t("customer.noName")}
                    </Link>
                  </TableCell>
                  <TableCell data-label={t("orders.items")} className="col-secondary">
                    {order.item_summary || "—"}
                  </TableCell>
                  <TableCell data-label={t("orders.total")} className="cell-number">
                    {formatMoney(locale, Number(order.total_amount), order.currency)}
                  </TableCell>
                  <TableCell data-label={t("orders.orderStatus")}>
                    <OrderStatusMark status={order.status} />
                  </TableCell>
                  <TableCell data-label={t("orders.channel")} className="col-secondary">
                    {order.channel ? channelLabels[order.channel] : t("customers.direct")}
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
        <PageLinks action="/orders" params={{ q: model.query, status: model.status === "all" ? "" : model.status }} page={model.page ?? 1} hasMore={model.hasMore ?? false} />
      </section>
    </RealReadFrame>
  );
}

export function RealOrderScreen({ model }: { readonly model: OrderRead }) {
  const t = useTranslations("integration");
  const locale = useLocale() as AppLocale;
  const order = model.order;
  const money = (value: number) => formatMoney(locale, value, order.currency);
  const total = order.items.reduce((sum, item) => sum + Number(item.quantity) * Number(item.unit_price), 0);
  const title = order.delivery_reference ? t("order.titleNumber", { number: order.delivery_reference }) : t("order.titleDate", { date: formatDay(locale, order.created_at) });
  return <RealReadFrame title="Order">
    <Card><CardHeader><CardTitle>{title}</CardTitle></CardHeader><CardContent>
      <dl className="business-facts">
        <div><dt>{t("order.created")}</dt><dd><strong>{formatDayTime(locale, order.created_at)}</strong></dd></div>
        <div><dt>{t("columns.status")}</dt><dd><OrderStatusMark status={order.status} /></dd></div>
        <div><dt>{t("order.customer")}</dt><dd><Link className="row-link" href={`/customers/${order.customer_id}`}>{order.customer_name ?? t("openCustomer")}</Link></dd></div>
      </dl>
    </CardContent></Card>
    <Card><CardHeader><CardTitle>{t("order.items")}</CardTitle></CardHeader><CardContent>
      <ul className="page-stack" aria-label={t("order.itemsCaption")}>
        {order.items.map(item => <li key={item.id}><strong>{item.product_name ?? t("order.unknownProduct")}</strong> · {t("order.quantity", { count: formatCount(locale, Number(item.quantity)) })} · {money(Number(item.unit_price))}</li>)}
      </ul>
      <BusinessFactList facts={[{ label: t("order.total"), value: money(total) }]} />
    </CardContent></Card>
    <div className="related-actions"><Link className="context-link" href="/orders">{t("order.back")}</Link></div>
  </RealReadFrame>;
}
