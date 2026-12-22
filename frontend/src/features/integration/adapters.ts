import { ApiError } from "@/services/api/client";
import type {
  CatalogDto,
  CatalogItemDto,
  ConversationDetailDto,
  ConversationSummaryDto,
  CustomerDto,
  CustomerSummaryDto,
  OrderDto,
  OrderSummaryDto,
} from "@/services/api/reads";
import { orderStatuses, readApi } from "@/services/api/reads";
import { uuidPattern } from "@/services/auth/configuration";

export type RealReadApi = ReturnType<typeof readApi>;
export type Query = Record<string, string | string[] | undefined>;
export function first(query: Query, key: string): string { const value = query[key]; return (Array.isArray(value) ? value[0] : value) ?? ""; }
function checkedId(id: string): string { if (!uuidPattern.test(id)) throw new ApiError("A valid resource reference is required.", 422, null); return id; }
/** `product` is set when the list shows one product; counts respect the search, `low` and `out` only products on sale. */
export interface CatalogRead { readonly mode: "REAL"; readonly query: string; readonly status: StockLevel; readonly product: string | null; readonly items: readonly CatalogItemDto[]; readonly counts: CatalogDto["counts"]; readonly lowStockMax: number; readonly page: number; readonly hasMore: boolean; }
/** `page` is 1-based; `hasMore` says a following page exists. */
export interface CustomersRead { readonly mode: "REAL"; readonly query: string; readonly items: readonly CustomerSummaryDto[]; readonly page?: number; readonly hasMore?: boolean; }
export interface CustomerRead { readonly mode: "REAL"; readonly customer: CustomerDto; }
export interface OrdersRead { readonly mode: "REAL"; readonly query: string; readonly status: string; readonly items: readonly OrderSummaryDto[]; readonly page?: number; readonly hasMore?: boolean; }
export interface OrderRead { readonly mode: "REAL"; readonly order: OrderDto; }
export const channels = ["WHATSAPP", "INSTAGRAM", "TELEGRAM", "WEB"] as const;
export type ConversationChannel = (typeof channels)[number];
export interface ConversationsRead { readonly mode: "REAL"; readonly items: readonly ConversationSummaryDto[]; readonly selected: ConversationDetailDto | null; readonly status: string; readonly channel?: ConversationChannel | "all"; readonly channelCounts?: Readonly<Record<ConversationChannel, number>>; readonly total?: number; /** The order staff came from; it fills the reply field with an unsent draft. */ readonly draftOrder?: OrderDto | null; }

/** Rows per list page; one extra row is asked for to know whether a next page exists. */
export const listPageSize = 50;
/** 1-based page number from `?page=`, capped so the offset stays sane. */
export function pageNumber(query: Query): number { const page = Number(first(query, "page")); return Number.isInteger(page) && page >= 1 && page <= 10000 ? page : 1; }
function pageParams(page: number): URLSearchParams { return new URLSearchParams({ limit: String(listPageSize + 1), offset: String((page - 1) * listPageSize) }); }

export const stockLevels = ["all", "low", "out"] as const;
export type StockLevel = (typeof stockLevels)[number];

/** Products with their price and stock. `?product=` narrows the list to one product (links from orders). */
export async function loadCatalog(api: RealReadApi, query: Query): Promise<CatalogRead> {
  const q = first(query, "q").trim();
  const status = stockLevels.find((level) => level === first(query, "status")) ?? "all";
  const product = first(query, "product");
  const page = pageNumber(query);
  const params = pageParams(page);
  if (q) params.set("q", q);
  if (status !== "all") params.set("stock", status);
  if (product) params.set("product_id", checkedId(product));
  const result = await api.catalog(params);
  return { mode: "REAL", query: q, status, product: product || null, items: result.items.slice(0, listPageSize), counts: result.counts, lowStockMax: result.low_stock_max, page, hasMore: result.items.length > listPageSize };
}

/** Stock used to have its own address; it now leads to the shared screen with the same query. */
export function stockRedirect(query: Query): string {
  const params = new URLSearchParams(Object.entries(query).flatMap(([key, value]) => value === undefined ? [] : [value].flat().map((item) => [key, item])));
  return params.size ? `/products?${params}` : "/products";
}

export async function loadCustomers(api: RealReadApi, query: Query): Promise<CustomersRead> {
  const q = first(query, "q").trim();
  const page = pageNumber(query);
  const rows = await api.customers(q || undefined, pageParams(page));
  return { mode: "REAL", query: q, items: rows.slice(0, listPageSize), page, hasMore: rows.length > listPageSize };
}

export async function loadCustomer(api: RealReadApi, id: string): Promise<CustomerRead> { return { mode: "REAL", customer: await api.customer(checkedId(id)) }; }

export async function loadOrders(api: RealReadApi, query: Query): Promise<OrdersRead> {
  const q = first(query, "q").trim();
  const rawStatus = first(query, "status");
  const status = orderStatuses.find((candidate) => candidate === rawStatus) ?? "";
  const page = pageNumber(query);
  const params = pageParams(page);
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  const result = await api.orders(params);
  return { mode: "REAL", query: q, status: status || "all", items: result.items.slice(0, listPageSize), page, hasMore: result.items.length > listPageSize };
}

export async function loadOrder(api: RealReadApi, id: string): Promise<OrderRead> { return { mode: "REAL", order: await api.order(checkedId(id)) }; }

export async function loadConversations(api: RealReadApi, query: Query, selectedId?: string): Promise<ConversationsRead> {
  const status = ["OPEN", "ESCALATED", "CLOSED"].includes(first(query, "status")) ? first(query, "status") : "";
  const all = await api.conversations(status || undefined);
  const channel = channels.find((candidate) => candidate === first(query, "channel")) ?? "all";
  const items = channel === "all" ? all : all.filter((item) => item.channel === channel);
  const channelCounts = Object.fromEntries(channels.map((candidate) => [candidate, all.filter((item) => item.channel === candidate).length])) as Record<ConversationChannel, number>;
  const id = selectedId ?? items[0]?.id;
  const selected = id ? await api.conversation(checkedId(id)) : null;
  return { mode: "REAL", items, selected, status: status || "all", channel, channelCounts, total: all.length, draftOrder: selected ? await loadDraftOrder(api, first(query, "order"), selected) : null };
}

/** The order named by `?order=`, only when it belongs to this conversation's customer. The chat opens without a draft otherwise. */
async function loadDraftOrder(api: RealReadApi, id: string, selected: ConversationDetailDto): Promise<OrderDto | null> {
  if (!uuidPattern.test(id)) return null;
  const order = await api.order(id).catch((error: unknown) => { if (error instanceof ApiError) return null; throw error; });
  return order?.customer_id === selected.conversation.customer_id ? order : null;
}
