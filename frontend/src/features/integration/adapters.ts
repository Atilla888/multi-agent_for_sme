import { ApiError } from "@/services/api/client";
import type {
  ConversationDetailDto,
  ConversationSummaryDto,
  CustomerDto,
  CustomerSummaryDto,
  InventoryDto,
  OrderDto,
  OrderSummaryDto,
  ProductDto,
  ProductPageDto,
  SalesDto,
} from "@/services/api/reads";
import { readApi } from "@/services/api/reads";
import { uuidPattern } from "@/services/auth/configuration";

export type RealReadApi = ReturnType<typeof readApi>;
export type Query = Record<string, string | string[] | undefined>;
export function first(query: Query, key: string): string { const value = query[key]; return (Array.isArray(value) ? value[0] : value) ?? ""; }
function checkedId(id: string): string { if (!uuidPattern.test(id)) throw new ApiError("A valid resource reference is required.", 422, null); return id; }
export interface ProductsRead { readonly mode: "REAL"; readonly query: string; readonly products: ProductPageDto; readonly selected: ProductDto | null; }
export interface InventoryRead { readonly mode: "REAL"; readonly query: string; readonly products: readonly ProductDto[]; readonly items: readonly InventoryDto[]; }
export interface CustomersRead { readonly mode: "REAL"; readonly query: string; readonly items: readonly CustomerSummaryDto[]; }
export interface CustomerRead { readonly mode: "REAL"; readonly customer: CustomerDto; }
export interface OrdersRead { readonly mode: "REAL"; readonly query: string; readonly status: string; readonly items: readonly OrderSummaryDto[]; readonly products: readonly ProductDto[]; }
export interface OrderRead { readonly mode: "REAL"; readonly order: OrderDto; }
export const channels = ["WHATSAPP", "INSTAGRAM", "TELEGRAM", "WEB"] as const;
export type ConversationChannel = (typeof channels)[number];
export interface ConversationsRead { readonly mode: "REAL"; readonly items: readonly ConversationSummaryDto[]; readonly selected: ConversationDetailDto | null; readonly status: string; readonly channel?: ConversationChannel | "all"; readonly channelCounts?: Readonly<Record<ConversationChannel, number>>; readonly total?: number; }
export interface AnalyticsRead { readonly mode: "REAL"; readonly start: string; readonly end: string; readonly report: SalesDto; }

export async function loadProducts(api: RealReadApi, query: Query): Promise<ProductsRead> {
  const q = first(query, "q").trim();
  let products: ProductPageDto = { items: [], next_id: null, next_name: null };
  if (q) {
    const params = new URLSearchParams({ q, limit: "25" });
    if (first(query, "after_id")) { params.set("after_id", checkedId(first(query, "after_id"))); params.set("after_name", first(query, "after_name")); }
    products = await api.products(params);
  }
  const id = first(query, "product");
  const selected = id ? await api.product(checkedId(id)) : products.items[0] ?? null;
  return { mode: "REAL", query: q, products, selected };
}

export async function loadInventory(api: RealReadApi, query: Query): Promise<InventoryRead> {
  const q = first(query, "q").trim();
  const id = first(query, "product");
  const products = id ? [await api.product(checkedId(id))] : q ? (await api.products(new URLSearchParams({ q, limit: "25" }))).items : [];
  const items = products.length ? await api.inventory(products.map(product => product.id)) : [];
  if (items.length !== products.length || products.some(product => !items.some(item => item.product_id === product.id))) throw new ApiError("Inventory response is incomplete.", 502, null);
  return { mode: "REAL", query: q, products, items };
}

export async function loadCustomers(api: RealReadApi, query: Query): Promise<CustomersRead> {
  const q = first(query, "q").trim();
  const items = await api.customers(q || undefined);
  return { mode: "REAL", query: q, items };
}

export async function loadCustomer(api: RealReadApi, id: string): Promise<CustomerRead> { return { mode: "REAL", customer: await api.customer(checkedId(id)) }; }

export async function loadOrders(api: RealReadApi, query: Query): Promise<OrdersRead> {
  const q = first(query, "q").trim();
  const rawStatus = first(query, "status");
  const status = ["CREATED", "CONFIRMED", "NEEDS_ATTENTION"].includes(rawStatus) ? rawStatus : "";
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  const page = await api.orders(params);
  return { mode: "REAL", query: q, status: status || "all", items: page.items, products: page.products };
}

export async function loadOrder(api: RealReadApi, id: string): Promise<OrderRead> { return { mode: "REAL", order: await api.order(checkedId(id)) }; }

const isoDay = /^\d{4}-\d{2}-\d{2}$/;
/** A picked day as the instant it starts (UTC), or null when the value is not a plain date. */
function dayStart(value: string): string | null { return isoDay.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00.000Z`)) ? `${value}T00:00:00.000Z` : null; }
/** The instant right after a picked day ends, because the report's end is exclusive. */
function dayAfter(value: string): string | null { const start = dayStart(value); return start ? new Date(Date.parse(start) + 86_400_000).toISOString() : null; }

export async function loadAnalytics(api: RealReadApi, query: Query, now = new Date()): Promise<AnalyticsRead> {
  const endDefault = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1));
  const startDefault = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 1, 1));
  // Date pickers send whole days (`from`, `to` inclusive); older links send exact instants (`start`, `end`).
  const start = dayStart(first(query, "from")) ?? (first(query, "start") || startDefault.toISOString());
  const end = dayAfter(first(query, "to")) ?? (first(query, "end") || endDefault.toISOString());
  const params = new URLSearchParams({ start, end, granularity: first(query, "granularity") || "DAY", target: first(query, "metric") || "CONFIRMED_ORDER_UNITS" });
  if (first(query, "product")) params.set("product_id", checkedId(first(query, "product")));
  return { mode: "REAL", start, end, report: await api.sales(params) };
}

export async function loadConversations(api: RealReadApi, query: Query, selectedId?: string): Promise<ConversationsRead> {
  const status = ["OPEN", "ESCALATED", "CLOSED"].includes(first(query, "status")) ? first(query, "status") : "";
  const all = await api.conversations(status || undefined);
  const channel = channels.find((candidate) => candidate === first(query, "channel")) ?? "all";
  const items = channel === "all" ? all : all.filter((item) => item.channel === channel);
  const channelCounts = Object.fromEntries(channels.map((candidate) => [candidate, all.filter((item) => item.channel === candidate).length])) as Record<ConversationChannel, number>;
  const id = selectedId ?? items[0]?.id;
  const selected = id ? await api.conversation(checkedId(id)) : null;
  return { mode: "REAL", items, selected, status: status || "all", channel, channelCounts, total: all.length };
}
