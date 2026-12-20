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
} from "@/services/api/reads";
import { readApi } from "@/services/api/reads";
import { uuidPattern } from "@/services/auth/configuration";

export type RealReadApi = ReturnType<typeof readApi>;
export type Query = Record<string, string | string[] | undefined>;
export function first(query: Query, key: string): string { const value = query[key]; return (Array.isArray(value) ? value[0] : value) ?? ""; }
function checkedId(id: string): string { if (!uuidPattern.test(id)) throw new ApiError("A valid resource reference is required.", 422, null); return id; }
/** `stock` is the selected product's inventory row, when the inventory read gave one. */
export interface ProductsRead { readonly mode: "REAL"; readonly query: string; readonly products: ProductPageDto; readonly selected: ProductDto | null; readonly stock?: InventoryDto | null; }
/** `next` is the cursor of the following page of matching products, when there is one. */
export interface InventoryRead { readonly mode: "REAL"; readonly query: string; readonly products: readonly ProductDto[]; readonly items: readonly InventoryDto[]; readonly next?: { readonly id: string; readonly name: string } | null; }
/** `page` is 1-based; `hasMore` says a following page exists. */
export interface CustomersRead { readonly mode: "REAL"; readonly query: string; readonly items: readonly CustomerSummaryDto[]; readonly page?: number; readonly hasMore?: boolean; }
export interface CustomerRead { readonly mode: "REAL"; readonly customer: CustomerDto; }
export interface OrdersRead { readonly mode: "REAL"; readonly query: string; readonly status: string; readonly items: readonly OrderSummaryDto[]; readonly page?: number; readonly hasMore?: boolean; }
export interface OrderRead { readonly mode: "REAL"; readonly order: OrderDto; }
export const channels = ["WHATSAPP", "INSTAGRAM", "TELEGRAM", "WEB"] as const;
export type ConversationChannel = (typeof channels)[number];
export interface ConversationsRead { readonly mode: "REAL"; readonly items: readonly ConversationSummaryDto[]; readonly selected: ConversationDetailDto | null; readonly status: string; readonly channel?: ConversationChannel | "all"; readonly channelCounts?: Readonly<Record<ConversationChannel, number>>; readonly total?: number; }

/** Rows per list page; one extra row is asked for to know whether a next page exists. */
export const listPageSize = 50;
/** 1-based page number from `?page=`, capped so the offset stays sane. */
export function pageNumber(query: Query): number { const page = Number(first(query, "page")); return Number.isInteger(page) && page >= 1 && page <= 10000 ? page : 1; }
function pageParams(page: number): URLSearchParams { return new URLSearchParams({ limit: String(listPageSize + 1), offset: String((page - 1) * listPageSize) }); }

export async function loadProducts(api: RealReadApi, query: Query): Promise<ProductsRead> {
  const q = first(query, "q").trim();
  let products: ProductPageDto = { items: [], next_id: null, next_name: null };
  if (q) {
    const params = new URLSearchParams({ q, limit: "25" });
    if (first(query, "after_id")) { params.set("after_id", checkedId(first(query, "after_id"))); params.set("after_name", first(query, "after_name")); }
    products = await api.products(params);
  }
  const id = first(query, "product");
  const selected = id ? await api.product(checkedId(id)) : null;
  // Stock on the product card is a nice-to-have: a failed stock read must not hide the product.
  const stock = selected ? (await api.inventory([selected.id]).catch(() => []))[0] ?? null : null;
  return { mode: "REAL", query: q, products, selected, stock };
}

/** Up to 100 matching products (two catalog pages), so a search like "air force" reaches every size. */
export async function loadInventory(api: RealReadApi, query: Query): Promise<InventoryRead> {
  const q = first(query, "q").trim();
  const id = first(query, "product");
  let products: ProductDto[] = [];
  let next: { id: string; name: string } | null = null;
  if (id) products = [await api.product(checkedId(id))];
  else if (q) {
    let after = first(query, "after_id") ? { id: checkedId(first(query, "after_id")), name: first(query, "after_name") } : null;
    for (let round = 0; round < 2; round += 1) {
      const params = new URLSearchParams({ q, limit: "50" });
      if (after) { params.set("after_id", after.id); params.set("after_name", after.name); }
      const page = await api.products(params);
      products = [...products, ...page.items];
      after = page.next_id && page.next_name ? { id: page.next_id, name: page.next_name } : null;
      if (!after) break;
    }
    next = after;
  }
  const chunks: string[][] = [];
  for (let start = 0; start < products.length; start += 50) chunks.push(products.slice(start, start + 50).map(product => product.id));
  const items = (await Promise.all(chunks.map(ids => api.inventory(ids)))).flat();
  if (items.length !== products.length || products.some(product => !items.some(item => item.product_id === product.id))) throw new ApiError("Inventory response is incomplete.", 502, null);
  return { mode: "REAL", query: q, products, items, next };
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
  const status = ["CREATED", "CONFIRMED", "NEEDS_ATTENTION"].includes(rawStatus) ? rawStatus : "";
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
  return { mode: "REAL", items, selected, status: status || "all", channel, channelCounts, total: all.length };
}
