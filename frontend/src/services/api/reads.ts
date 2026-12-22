import type { ApiClient } from "./client";
import { ApiError } from "./client";
import { uuidPattern } from "@/services/auth/configuration";

export interface PrincipalDto { subject: string; kind: "USER"; role: "OWNER" | "OPERATOR" | "PLATFORM_ADMIN"; business_id: string; business_name: string | null; display_name: string | null; expires_at: string; }
export interface BusinessProfileDto { id: string; name: string; timezone: string; version: number; }
export interface ProductDto { id: string; sku: string; name: string; unit_price: string; currency: string; active: boolean; version: number; }
export interface ProductPageDto { items: ProductDto[]; next_name: string | null; next_id: string | null; }
export interface InventoryDto { id: string; product_id: string; available_quantity: string; reserved_quantity: string; version: number; observed_at: string; }
export interface CustomerDto {
  id: string;
  display_name: string | null;
  version: number;
  channel?: "TELEGRAM" | "WHATSAPP" | "INSTAGRAM" | "WEB" | null;
  external_user_id?: string | null;
  conversations?: ConversationSummaryDto[];
  orders?: OrderSummaryDto[];
  products?: ProductDto[];
}
export interface CustomerSummaryDto {
  id: string;
  display_name: string | null;
  channel: "TELEGRAM" | "WHATSAPP" | "INSTAGRAM" | "WEB" | null;
  external_user_id: string | null;
  conversation_count: number;
  order_count: number;
  version: number;
  created_at: string;
  updated_at: string;
}
export const orderStatuses = ["CREATED", "CONFIRMED", "NEEDS_ATTENTION", "CANCELLED"] as const;
export type OrderStatus = (typeof orderStatuses)[number];
/** One order line. `available_quantity` is the free stock of the product now; null when stock is not recorded. */
export interface OrderItemDto { id: string; product_id: string; product_name: string | null; quantity: string; reserved_quantity: string; unit_price: string; version: number; available_quantity: string | null; }
/** An order. `channel_connected` says whether a message can reach the customer; null when the response does not say. */
export interface OrderDto { id: string; customer_id: string; customer_name: string | null; status: OrderStatus; currency: string; version: number; created_at: string; delivery_reference: string | null; channel: "TELEGRAM" | "WHATSAPP" | "INSTAGRAM" | "WEB" | null; channel_connected: boolean | null; conversation_id: string | null; items: OrderItemDto[]; }
export interface OrderSummaryDto {
  id: string;
  customer_id: string;
  customer_name: string | null;
  channel: "TELEGRAM" | "WHATSAPP" | "INSTAGRAM" | "WEB" | null;
  external_user_id: string | null;
  status: OrderStatus;
  currency: string;
  total_amount: string;
  total_quantity: string;
  reserved_quantity: string;
  item_summary: string;
  version: number;
  created_at: string;
  updated_at: string;
  delivery_reference: string | null;
}
export interface OrderPageDto { items: OrderSummaryDto[]; products: ProductDto[]; }
/** What waits for a person: escalated conversations and orders with status NEEDS_ATTENTION. */
export interface AttentionDto { conversations: number; orders: number; total: number; }
/** A product with its price and stock; the stock fields are null together when stock was never recorded. */
export interface CatalogItemDto { id: string; name: string; unit_price: string; currency: string; active: boolean; available_quantity: string | null; reserved_quantity: string | null; observed_at: string | null; }
/** `low` counts products with 1 to `low_stock_max` left, `out` those with none; both only products on sale. */
export interface CatalogDto { items: CatalogItemDto[]; counts: { all: number; low: number; out: number }; low_stock_max: number; }
export interface OpenedConversationDto { id: string; customer_id: string; created: boolean; }
export interface ConversationSummaryDto { id: string; customer_id: string; customer_name: string | null; channel: "TELEGRAM" | "WHATSAPP" | "INSTAGRAM" | "WEB" | null; status: "OPEN" | "ESCALATED" | "CLOSED"; last_message: string | null; last_direction: "INBOUND" | "OUTBOUND" | null; last_at: string | null; run_status: "RUNNING" | "WAITING_HUMAN" | "SUCCEEDED" | "FAILED" | null; active_agent: "Consultant" | "Support" | "Analytics" | null; outcome: string | null; version: number; updated_at: string; }
export interface ConversationMessageDto { id: string; direction: "INBOUND" | "OUTBOUND"; body: string; status: string; created_at: string; edited?: boolean; }
export interface ConversationRunDto { id: string; status: "RUNNING" | "WAITING_HUMAN" | "SUCCEEDED" | "FAILED"; active_agent: "Consultant" | "Support" | "Analytics" | null; agents: readonly ("Consultant" | "Support" | "Analytics")[]; outcome: string | null; handoff_count: number; mode: "SINGLE" | "STATIC_MULTI" | "ADAPTIVE_MULTI"; routing_confidence: "HIGH" | "MEDIUM" | "LOW" | "UNKNOWN"; created_at: string; }
export interface ConversationDetailDto { conversation: ConversationSummaryDto; messages: ConversationMessageDto[]; runs: ConversationRunDto[]; channel_connected: boolean | null; }
/** GET /analytics/breakdown: confirmed orders in [start, end), their revenue and the best-selling models by revenue. */
export interface ForecastPointDto { date: string; predicted: number; low: number; high: number; }
export interface SalesForecastDto {
  target_definition: "CONFIRMED_ORDER_UNITS" | "CONFIRMED_ORDER_VALUE";
  unit: string;
  history_through: string;
  series: ForecastPointDto[];
  history: { date: string; actual: number }[];
  total: { predicted: number; low: number; high: number };
  model: { version: string; algorithm: string; trained_through: string; backtest_mase: number; baseline_mase: number };
}
/** Where an answer may send the owner; a record's own link also carries its ID. */
export const assistantTargets = ["home", "conversations", "needs_attention", "products", "products_low", "products_out", "orders", "orders_waiting", "customers", "documents", "channels", "reports", "settings", "order", "customer", "conversation"] as const;
export interface AssistantLinkDto { target: (typeof assistantTargets)[number]; id: string | null; label: string | null; }
export interface AssistantAnswerDto { answer: string; thread_id: string; links: AssistantLinkDto[]; }
export interface AssistantQuestionDto { question: string; path: string; locale: string; thread_id?: string; }
export interface SalesBreakdownDto { orders: number; value: string; average_check: string | null; top_models: { name: string; units: string; value: string }[]; }
export interface SalesDto { series: { period: string; currency: string; value: string }[]; target_definition: "CONFIRMED_ORDER_UNITS" | "CONFIRMED_ORDER_VALUE"; included_statuses: ["CONFIRMED"]; event_timestamp: "orders.created_at"; cutoff: string; as_of: string; granularity: "DAY" | "WEEK" | "MONTH"; currency_scope: "PER_CURRENCY"; product_id: string | null; }

function invalid(): never { throw new ApiError("Invalid backend read response.", 502, null); }
function object(value: unknown): Record<string, unknown> { return value && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : invalid(); }
function string(value: unknown): string { return typeof value === "string" && value.length <= 5000 ? value : invalid(); }
function nullable(value: unknown): string | null { return value === null ? null : string(value); }
function uuid(value: unknown): string { const result = string(value); return uuidPattern.test(result) ? result : invalid(); }
function number(value: unknown): number { return typeof value === "number" && Number.isSafeInteger(value) && value >= 1 ? value : invalid(); }
function decimal(value: unknown): string { const result = string(value); return /^\d{1,14}(\.\d{1,4})?$/.test(result) ? result : invalid(); }
function date(value: unknown): string { const result = string(value); return Number.isFinite(Date.parse(result)) ? result : invalid(); }
function currency(value: unknown): string { const result = string(value); return /^[A-Z]{3}$/.test(result) ? result : invalid(); }
function list(value: unknown, limit = 50): unknown[] { return Array.isArray(value) && value.length <= limit ? value : invalid(); }
function literal<T extends string>(value: unknown, allowed: readonly T[]): T { return allowed.includes(value as T) ? value as T : invalid(); }

export function parsePrincipal(value: unknown): PrincipalDto {
  const v = object(value);
  return { subject: uuid(v.subject), kind: literal(v.kind, ["USER"]), role: literal(v.role, ["OWNER", "OPERATOR", "PLATFORM_ADMIN"]), business_id: uuid(v.business_id), business_name: nullable(v.business_name), display_name: nullable(v.display_name), expires_at: date(v.expires_at) };
}
export function parseProfileName(value: unknown): string {
  return string(object(value).display_name);
}
export function parseBusinessProfile(value: unknown): BusinessProfileDto {
  const v = object(value);
  if (typeof v.name !== "string" || typeof v.timezone !== "string") throw new Error("Unexpected business profile");
  return { id: uuid(v.id), name: v.name, timezone: v.timezone, version: number(v.version) };
}

export function parseProduct(value: unknown): ProductDto {
  const v = object(value);
  if (typeof v.active !== "boolean") invalid();
  return { id: uuid(v.id), sku: string(v.sku), name: string(v.name), unit_price: decimal(v.unit_price), currency: currency(v.currency), active: v.active, version: number(v.version) };
}
export function parseProducts(value: unknown): ProductPageDto {
  const v = object(value);
  const nextId = v.next_id === null ? null : uuid(v.next_id);
  const nextName = nullable(v.next_name);
  if ((nextId === null) !== (nextName === null)) invalid();
  return { items: list(v.items).map(parseProduct), next_id: nextId, next_name: nextName };
}
export function parseInventory(value: unknown): InventoryDto[] {
  return list(object(value).items).map(item => { const v = object(item); return { id: uuid(v.id), product_id: uuid(v.product_id), available_quantity: decimal(v.available_quantity), reserved_quantity: decimal(v.reserved_quantity), version: number(v.version), observed_at: date(v.observed_at) }; });
}
export function parseCustomer(value: unknown): CustomerDto {
  const v = object(value);
  return {
    id: uuid(v.id),
    display_name: nullable(v.display_name),
    version: number(v.version),
    channel: optional(v.channel, (c) => literal(c, channels)),
    external_user_id: optional(v.external_user_id, string),
    conversations: v.conversations === undefined ? [] : list(v.conversations, 100).map(parseConversationSummary),
    orders: v.orders === undefined ? [] : list(v.orders, 100).map(parseOrderSummary),
    products: v.products === undefined ? [] : list(v.products, 100).map(parseProduct),
  };
}
export function parseCustomerSummary(value: unknown): CustomerSummaryDto {
  const v = object(value);
  return {
    id: uuid(v.id),
    display_name: nullable(v.display_name),
    channel: optional(v.channel, (c) => literal(c, channels)),
    external_user_id: optional(v.external_user_id, string),
    conversation_count: count(v.conversation_count),
    order_count: count(v.order_count),
    version: number(v.version),
    created_at: date(v.created_at),
    updated_at: date(v.updated_at),
  };
}
export function parseCustomers(value: unknown): CustomerSummaryDto[] {
  return list(object(value).items, 100).map(parseCustomerSummary);
}
export function parseOrderSummary(value: unknown): OrderSummaryDto {
  const v = object(value);
  return {
    id: uuid(v.id),
    customer_id: uuid(v.customer_id),
    customer_name: optional(v.customer_name, string),
    channel: optional(v.channel, (c) => literal(c, channels)),
    external_user_id: optional(v.external_user_id, string),
    status: literal(v.status, orderStatuses),
    currency: currency(v.currency),
    total_amount: decimal(v.total_amount),
    total_quantity: decimal(v.total_quantity),
    reserved_quantity: decimal(v.reserved_quantity),
    item_summary: string(v.item_summary),
    version: number(v.version),
    created_at: date(v.created_at),
    updated_at: date(v.updated_at),
    delivery_reference: optional(v.delivery_reference, string),
  };
}
export function parseOrders(value: unknown): OrderPageDto {
  const v = object(value);
  return {
    items: list(v.items, 100).map(parseOrderSummary),
    products: v.products === undefined ? [] : list(v.products, 100).map(parseProduct),
  };
}
export function parseOrder(value: unknown): OrderDto {
  const v = object(value);
  return { id: uuid(v.id), customer_id: uuid(v.customer_id), customer_name: optional(v.customer_name, string), status: literal(v.status, orderStatuses), currency: currency(v.currency), version: number(v.version), created_at: date(v.created_at), delivery_reference: nullable(v.delivery_reference), channel: optional(v.channel, (c) => literal(c, channels)), channel_connected: optional(v.channel_connected, bool), conversation_id: optional(v.conversation_id, uuid), items: list(v.items, 1000).map(item => { const line = object(item); return { id: uuid(line.id), product_id: uuid(line.product_id), product_name: optional(line.product_name, string), quantity: decimal(line.quantity), reserved_quantity: decimal(line.reserved_quantity), unit_price: decimal(line.unit_price), version: number(line.version), available_quantity: optional(line.available_quantity, decimal) }; }) };
}
export function parseAttention(value: unknown): AttentionDto {
  const v = object(value);
  return { conversations: count(v.conversations), orders: count(v.orders), total: count(v.total) };
}
export function parseCatalog(value: unknown): CatalogDto {
  const v = object(value);
  const counts = object(v.counts);
  return {
    items: list(v.items, 100).map((item) => {
      const row = object(item);
      return {
        id: uuid(row.id), name: string(row.name), unit_price: decimal(row.unit_price), currency: currency(row.currency), active: bool(row.active),
        available_quantity: optional(row.available_quantity, decimal), reserved_quantity: optional(row.reserved_quantity, decimal), observed_at: optional(row.observed_at, date),
      };
    }),
    counts: { all: count(counts.all), low: count(counts.low), out: count(counts.out) },
    low_stock_max: count(v.low_stock_max),
  };
}
export function parseOpenedConversation(value: unknown): OpenedConversationDto {
  const v = object(value);
  return { id: uuid(v.id), customer_id: uuid(v.customer_id), created: bool(v.created) };
}
function finite(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : invalid();
}
function isoDay(value: unknown): string {
  const text = string(value);
  return /^\d{4}-\d{2}-\d{2}$/.test(text) ? text : invalid();
}
export function parseSalesForecast(value: unknown): SalesForecastDto {
  const v = object(value);
  const range = (item: unknown) => { const r = object(item); return { predicted: finite(r.predicted), low: finite(r.low), high: finite(r.high) }; };
  const model = object(v.model);
  return {
    target_definition: literal(v.target_definition, ["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]),
    unit: string(v.unit),
    history_through: isoDay(v.history_through),
    series: list(v.series, 14).map((item) => ({ date: isoDay(object(item).date), ...range(item) })),
    history: list(v.history, 400).map((item) => { const h = object(item); return { date: isoDay(h.date), actual: finite(h.actual) }; }),
    total: range(v.total),
    model: { version: string(model.version), algorithm: string(model.algorithm), trained_through: isoDay(model.trained_through), backtest_mase: finite(model.backtest_mase), baseline_mase: finite(model.baseline_mase) },
  };
}
export function parseAssistantAnswer(value: unknown): AssistantAnswerDto {
  const v = object(value);
  return {
    answer: string(v.answer), thread_id: uuid(v.thread_id),
    links: list(v.links, 5).map((item) => { const link = object(item); return { target: literal(link.target, assistantTargets), id: link.id === null ? null : uuid(link.id), label: nullable(link.label) }; }),
  };
}
export function parseSalesBreakdown(value: unknown): SalesBreakdownDto {
  const v = object(value);
  return {
    orders: typeof v.orders === "number" && Number.isSafeInteger(v.orders) && v.orders >= 0 ? v.orders : invalid(),
    value: decimal(v.value),
    average_check: v.average_check === null || v.average_check === undefined ? null : decimal(v.average_check),
    top_models: list(v.top_models, 50).map((item) => { const model = object(item); return { name: string(model.name), units: decimal(model.units), value: decimal(model.value) }; }),
  };
}
export function parseSales(value: unknown): SalesDto {
  const v = object(value);
  if (!Array.isArray(v.included_statuses) || v.included_statuses.length !== 1 || v.included_statuses[0] !== "CONFIRMED") invalid();
  return { series: list(v.series, 10000).map(item => { const p = object(item); return { period: date(p.period), currency: currency(p.currency), value: decimal(p.value) }; }), target_definition: literal(v.target_definition, ["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]), included_statuses: ["CONFIRMED"], event_timestamp: literal(v.event_timestamp, ["orders.created_at"]), cutoff: date(v.cutoff), as_of: date(v.as_of), granularity: literal(v.granularity, ["DAY", "WEEK", "MONTH"]), currency_scope: literal(v.currency_scope, ["PER_CURRENCY"]), product_id: v.product_id === null ? null : uuid(v.product_id) };
}

const channels = ["TELEGRAM", "WHATSAPP", "INSTAGRAM", "WEB"] as const;
const runStatuses = ["RUNNING", "WAITING_HUMAN", "SUCCEEDED", "FAILED"] as const;
const agents = ["Consultant", "Support", "Analytics"] as const;
function optional<T>(value: unknown, parse: (value: unknown) => T): T | null { return value === null || value === undefined ? null : parse(value); }
function count(value: unknown): number { return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : invalid(); }

export function parseConversationSummary(value: unknown): ConversationSummaryDto {
  const v = object(value);
  return { id: uuid(v.id), customer_id: uuid(v.customer_id), customer_name: nullable(v.customer_name), channel: optional(v.channel, (c) => literal(c, channels)), status: literal(v.status, ["OPEN", "ESCALATED", "CLOSED"]), last_message: nullable(v.last_message), last_direction: optional(v.last_direction, (d) => literal(d, ["INBOUND", "OUTBOUND"])), last_at: optional(v.last_at, date), run_status: optional(v.run_status, (r) => literal(r, runStatuses)), active_agent: optional(v.active_agent, (a) => literal(a, agents)), outcome: nullable(v.outcome), version: number(v.version), updated_at: date(v.updated_at) };
}
export function parseConversations(value: unknown): ConversationSummaryDto[] { return list(object(value).items, 100).map(parseConversationSummary); }
export function parseConversationMessage(value: unknown): ConversationMessageDto {
  const m = object(value);
  return { id: uuid(m.id), direction: literal(m.direction, ["INBOUND", "OUTBOUND"]), body: string(m.body), status: string(m.status), created_at: date(m.created_at), edited: m.edited === true };
}
export function parseConversationDetail(value: unknown): ConversationDetailDto {
  const v = object(value);
  return {
    conversation: parseConversationSummary(v.conversation),
    messages: list(v.messages, 200).map(parseConversationMessage),
    runs: list(v.runs, 50).map(item => { const r = object(item); return { id: uuid(r.id), status: literal(r.status, runStatuses), active_agent: optional(r.active_agent, (a) => literal(a, agents)), agents: Array.isArray(r.agents) ? r.agents.slice(0, 3).map((a) => literal(a, agents)) : [], outcome: nullable(r.outcome), handoff_count: count(r.handoff_count), mode: literal(r.mode, ["SINGLE", "STATIC_MULTI", "ADAPTIVE_MULTI"]), routing_confidence: literal(r.routing_confidence, ["HIGH", "MEDIUM", "LOW", "UNKNOWN"]), created_at: date(r.created_at) }; }),
    channel_connected: optional(v.channel_connected, bool),
  };
}

// ---- Owner onboarding: what the assistant knows (see docs/STORE_DATA_API.md) ----

export type ImportKind = "catalog" | "sales";
export const importKinds: readonly ImportKind[] = ["catalog", "sales"];
/** A row problem or a file error, as the backend reports it: a code plus parameters, never a sentence. */
export interface CodedProblemDto { code: string; params: Record<string, string>; }
export interface ImportFieldDto { key: string; required: boolean; }
export interface ImportColumnDto { index: number; header: string; field: string | null; samples: string[]; }
export interface ImportPreviewRowDto { line: number; values: Record<string, string>; problem: CodedProblemDto | null; }
export interface ImportPreviewDto {
  kind: ImportKind; file_name: string; rows_total: number; fields: ImportFieldDto[]; columns: ImportColumnDto[];
  missing_required: string[]; preview: ImportPreviewRowDto[]; problems_total: number;
}
export interface ImportSkippedDto { line: number; code: string; params: Record<string, string>; }
export interface ImportResultDto { kind: ImportKind; rows: number; imported: number; created: number; updated: number; skipped: ImportSkippedDto[]; skipped_total: number; }
export interface ImportHistoryDto { kind: ImportKind; file_name: string | null; rows: number; imported: number; at: string; }
export interface AssistantKnowledgeDto { products: number; in_stock: number; stock_updated_at: string | null; sales: number; rules: number; last_sale_at: string | null; }
export interface ShopRuleDto { id: string; question: string; answer: string; updated_at: string | null; }
/** Field name → column index, as confirmed by the owner. */
export type ImportMapping = Record<string, number>;

function text(value: unknown, max = 20_000): string { return typeof value === "string" && value.length <= max ? value : invalid(); }
function cellText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return typeof value === "string" ? value.slice(0, 2000) : "";
}
function params(value: unknown): Record<string, string> {
  if (value === null || value === undefined) return {};
  return Object.fromEntries(Object.entries(object(value)).map(([key, item]) => [key, cellText(item)]));
}
function problemCode(value: unknown): string { const result = string(value); return /^[A-Z][A-Z0-9_]{0,63}$/.test(result) ? result : invalid(); }
function fieldKey(value: unknown): string { const result = string(value); return /^[a-z][a-z0-9_]{0,40}$/.test(result) ? result : invalid(); }
function ruleId(value: unknown): string { const id = typeof value === "number" && Number.isSafeInteger(value) ? String(value) : string(value); return /^[A-Za-z0-9_-]{1,100}$/.test(id) ? id : invalid(); }
function importKind(value: unknown): ImportKind {
  // Older uploads were recorded per file type; products and stock are both the catalog now.
  if (value === "products" || value === "inventory") return "catalog";
  return literal(value, importKinds);
}

export function parseCodedProblem(value: unknown): CodedProblemDto | null {
  if (value === null || value === undefined) return null;
  const v = object(value);
  return { code: problemCode(v.code), params: params(v.params) };
}
export function parseImportPreview(value: unknown): ImportPreviewDto {
  const v = object(value);
  return {
    kind: literal(v.kind, importKinds),
    file_name: typeof v.file_name === "string" ? v.file_name.slice(0, 300) : "",
    rows_total: count(v.rows_total),
    fields: list(v.fields, 40).map(item => { const f = object(item); return { key: fieldKey(f.key), required: f.required === true }; }),
    columns: list(v.columns, 500).map(item => {
      const c = object(item);
      return { index: count(c.index), header: cellText(c.header).slice(0, 300), field: c.field === null || c.field === undefined ? null : fieldKey(c.field), samples: list(c.samples ?? [], 50).map(cellText) };
    }),
    missing_required: list(v.missing_required ?? [], 40).map(fieldKey),
    preview: list(v.preview ?? [], 50).map(item => {
      const r = object(item);
      return { line: count(r.line), values: params(r.values), problem: parseCodedProblem(r.problem) };
    }),
    problems_total: v.problems_total === undefined ? 0 : count(v.problems_total),
  };
}
export function parseImportResult(value: unknown): ImportResultDto {
  const v = object(value);
  return {
    kind: literal(v.kind, importKinds), rows: count(v.rows), imported: count(v.imported),
    created: v.created === undefined ? 0 : count(v.created), updated: v.updated === undefined ? 0 : count(v.updated),
    skipped: list(v.skipped ?? [], 1000).map(item => { const s = object(item); return { line: count(s.line), code: problemCode(s.code), params: params(s.params) }; }),
    skipped_total: v.skipped_total === undefined ? 0 : count(v.skipped_total),
  };
}
/** Upload history; an entry this screen cannot read is left out rather than failing the page. */
export function parseImportHistory(value: unknown): ImportHistoryDto[] {
  return list(object(value).items, 200).flatMap(item => {
    try {
      const v = object(item);
      const rows = count(v.rows);
      return [{ kind: importKind(v.kind), file_name: typeof v.file_name === "string" && v.file_name ? v.file_name.slice(0, 300) : null, rows, imported: v.imported === undefined ? rows : count(v.imported), at: date(v.at) }];
    } catch { return []; }
  });
}
export function parseAssistantKnowledge(value: unknown): AssistantKnowledgeDto {
  const v = object(value);
  return {
    products: count(v.products), in_stock: count(v.in_stock ?? 0), stock_updated_at: optional(v.stock_updated_at, date),
    sales: count(v.sales ?? 0), rules: count(v.rules ?? 0), last_sale_at: optional(v.last_sale_at, date),
  };
}
export function parseShopRule(value: unknown): ShopRuleDto {
  const v = object(value);
  return { id: ruleId(v.id), question: text(v.question, 1000), answer: text(v.answer), updated_at: optional(v.updated_at, date) };
}
export function parseShopRules(value: unknown): ShopRuleDto[] { return list(object(value).items, 500).map(parseShopRule); }
/** The messengers the owner connects from the Channels page; the path names are their lowercase forms. */
export type MessengerChannel = "TELEGRAM" | "WHATSAPP" | "INSTAGRAM";
export const messengerChannels: readonly MessengerChannel[] = ["TELEGRAM", "WHATSAPP", "INSTAGRAM"];
/** What the owner pastes once into the Meta dashboard; callback_url is null until the platform has a public address. */
export interface ChannelSetupDto { callback_url: string | null; verify_token: string; }
export interface ChannelStatusDto { channel: MessengerChannel; connected: boolean; account: string | null; connected_at: string | null; last_message_at: string | null; setup: ChannelSetupDto | null; }
export interface ChannelsDto { public_url_ready: boolean; items: ChannelStatusDto[]; }
/** Keys exactly as the backend expects them for each channel. */
export type ChannelCredentials =
  | { readonly channel: "TELEGRAM"; readonly bot_token: string }
  | { readonly channel: "WHATSAPP"; readonly phone_number_id: string; readonly access_token: string; readonly app_secret: string }
  | { readonly channel: "INSTAGRAM"; readonly access_token: string; readonly app_secret: string };

function bool(value: unknown): boolean { return typeof value === "boolean" ? value : invalid(); }
function channelSetup(value: unknown): ChannelSetupDto {
  const v = object(value);
  const url = v.callback_url === null || v.callback_url === undefined ? null : text(v.callback_url, 2000);
  return { callback_url: url && /^https:\/\/[^\s]+$/.test(url) ? url : null, verify_token: text(v.verify_token, 500) };
}
export function parseChannelStatus(value: unknown): ChannelStatusDto {
  const v = object(value);
  return {
    channel: literal(v.channel, messengerChannels), connected: bool(v.connected), account: optional(v.account, (item) => text(item, 200)),
    connected_at: optional(v.connected_at, date), last_message_at: optional(v.last_message_at, date), setup: optional(v.setup, channelSetup),
  };
}
export function parseChannels(value: unknown): ChannelsDto {
  const v = object(value);
  return { public_url_ready: bool(v.public_url_ready), items: list(v.items, 10).map(parseChannelStatus) };
}
export function parseExtractedText(value: unknown): string { return text(object(value).text, 200_000); }

/** Header value for the original file name (the backend decodes it). */
export function encodeFileName(name: string): string { return encodeURIComponent(name.slice(0, 255)); }

/** Tables can be large (up to 25 MB) and rules are indexed synchronously, so allow much longer than reads. */
const uploadTimeoutMs = 120_000;

function upload(file: ArrayBuffer, fileName: string): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeFileName(fileName) }, body: file, signal: AbortSignal.timeout(uploadTimeoutMs) };
}

export function readApi(client: ApiClient) {
  return {
    me: async () => parsePrincipal(await client.request("/me")),
    business: async () => parseBusinessProfile(await client.request("/business")),
    products: async (query: URLSearchParams) => parseProducts(await client.request(`/products?${query}`)),
    product: async (id: string) => parseProduct(await client.request(`/products/${encodeURIComponent(id)}`)),
    inventory: async (ids: readonly string[]) => parseInventory(await client.request(`/inventory?${new URLSearchParams(ids.map(id => ["product_id", id]))}`)),
    customers: async (q?: string, query?: URLSearchParams) => { const params = new URLSearchParams(query); if (q) params.set("q", q); const search = params.toString(); return parseCustomers(await client.request(search ? `/customers?${search}` : "/customers")); },
    customer: async (id: string) => parseCustomer(await client.request(`/customers/${encodeURIComponent(id)}`)),
    orders: async (query?: URLSearchParams) => parseOrders(await client.request(query && query.toString() ? `/orders?${query}` : "/orders")),
    order: async (id: string) => parseOrder(await client.request(`/orders/${encodeURIComponent(id)}`)),
    attention: async () => parseAttention(await client.request("/attention")),
    catalog: async (query: URLSearchParams) => parseCatalog(await client.request(`/catalog?${query}`)),
    /** Both send the version on screen, so a decision never lands on an order someone else has changed. */
    confirmOrder: async (id: string, version: number) =>
      parseOrder(await client.request(`/orders/${encodeURIComponent(id)}/confirm`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version }) })),
    cancelOrder: async (id: string, version: number) =>
      parseOrder(await client.request(`/orders/${encodeURIComponent(id)}/cancel`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version }) })),
    /** The customer's open conversation, or a new one; nothing is sent to the customer. */
    openConversation: async (customerId: string) => parseOpenedConversation(await client.request(`/customers/${encodeURIComponent(customerId)}/conversation`, { method: "POST" })),
    createOrder: async (payload: { customer_id: string; items: { product_id: string; quantity: string }[]; reserve_inventory: boolean }) =>
      parseOrder(await client.request("/orders", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })),
    sales: async (query: URLSearchParams) => parseSales(await client.request(`/analytics/sales?${query}`)),
    salesBreakdown: async (query: URLSearchParams) => parseSalesBreakdown(await client.request(`/analytics/breakdown?${query}`)),
    /** Slow on purpose: the backend may look several things up before it answers. */
    askAssistant: async (payload: AssistantQuestionDto) =>
      parseAssistantAnswer(await client.request("/assistant/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal: AbortSignal.timeout(115_000) })),
    salesForecast: async (query: URLSearchParams) => parseSalesForecast(await client.request(`/analytics/forecast?${query}`, { signal: AbortSignal.timeout(30_000) })),
    conversations: async (status?: string) => parseConversations(await client.request(status ? `/conversations?${new URLSearchParams({ status })}` : "/conversations")),
    conversation: async (id: string) => parseConversationDetail(await client.request(`/conversations/${encodeURIComponent(id)}`)),
    replyConversation: async (id: string, body: string) =>
      parseConversationMessage(await client.request(`/conversations/${encodeURIComponent(id)}/messages`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body }) })),
    editConversationMessage: async (id: string, messageId: string, body: string, notifyWhatsapp = true) =>
      parseConversationMessage(
        await client.request(`/conversations/${encodeURIComponent(id)}/messages/${encodeURIComponent(messageId)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ body, notify_whatsapp: notifyWhatsapp }),
        }),
      ),
    clearConversationMessages: async (id: string) =>
      await client.request<{ cleared: boolean }>(`/conversations/${encodeURIComponent(id)}/messages`, { method: "DELETE" }),
    // Owner onboarding ("What your assistant knows"). The backend rejects non-owners with 403.
    assistantKnowledge: async () => parseAssistantKnowledge(await client.request("/assistant/knowledge")),
    imports: async () => parseImportHistory(await client.request("/imports")),
    previewImport: async (kind: ImportKind, file: ArrayBuffer, fileName: string) =>
      parseImportPreview(await client.request(`/imports/${encodeURIComponent(kind)}/preview`, upload(file, fileName))),
    /** Partial import: good rows are saved, skipped rows are reported. Without a mapping the backend detects columns itself. */
    runImport: async (kind: ImportKind, file: ArrayBuffer, fileName: string, mapping?: ImportMapping) =>
      parseImportResult(await client.request(`/imports/${encodeURIComponent(kind)}${mapping ? `?${new URLSearchParams({ mapping: JSON.stringify(mapping) })}` : ""}`, upload(file, fileName))),
    rules: async () => parseShopRules(await client.request("/rules")),
    createRule: async (question: string, answer: string) =>
      parseShopRule(await client.request("/rules", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, answer }), signal: AbortSignal.timeout(uploadTimeoutMs) })),
    updateRule: async (id: string, question: string, answer: string) =>
      parseShopRule(await client.request(`/rules/${encodeURIComponent(id)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, answer }), signal: AbortSignal.timeout(uploadTimeoutMs) })),
    deleteRule: async (id: string) => { await client.request<unknown>(`/rules/${encodeURIComponent(id)}`, { method: "DELETE" }); return { deleted: true as const }; },
    // Messenger connections. Reading is open to staff; connecting and disconnecting are owner-only (403 otherwise).
    channels: async () => parseChannels(await client.request("/channels")),
    connectChannel: async ({ channel, ...credentials }: ChannelCredentials) =>
      parseChannelStatus(await client.request(`/channels/${channel.toLowerCase()}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(credentials), signal: AbortSignal.timeout(30_000) })),
    disconnectChannel: async (channel: MessengerChannel) => { await client.request<unknown>(`/channels/${channel.toLowerCase()}`, { method: "DELETE", signal: AbortSignal.timeout(30_000) }); return { disconnected: true as const }; },
    extractRuleText: async (file: ArrayBuffer, fileName: string) => parseExtractedText(await client.request("/rules/extract", upload(file, fileName))),
  };
}

/** The few staff writes the backend allows; each is version-checked there. */
export function writeApi(client: ApiClient) {
  return {
    /** Changes the signed-in person's own name; the backend takes the person from the token. */
    renameProfile: async (name: string) => parseProfileName(await client.request("/me", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ display_name: name }) })),
    renameBusiness: async (name: string, version: number) => parseBusinessProfile(await client.request("/business", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, version }) })),
  };
}
