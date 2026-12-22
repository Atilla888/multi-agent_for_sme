/**
 * Stub read models for the live-data screens, so `npm run preview` can render them without the
 * backend. Every value goes through the same parsers the real API responses use.
 */
import { parseCatalog, parseConversationDetail, parseConversations, parseCustomer, parseOrder, parseSales, parseSalesBreakdown } from "@/services/api/reads";
import { salesBreakdownFrom, salesHistoryFrom, type SalesBreakdown, type SalesHistory } from "@/features/analytics";
import type { CatalogRead, ConversationsRead, CustomerRead, OrderRead } from "@/features/integration/adapters";

const lamp = "00000000-0000-4000-8000-000000000101";
const chair = "00000000-0000-4000-8000-000000000102";
const shelf = "00000000-0000-4000-8000-000000000103";
const amina = "00000000-0000-4000-8000-000000000201";
const mira = "00000000-0000-4000-8000-000000000202";
const dana = "00000000-0000-4000-8000-000000000203";
const firstConversation = "00000000-0000-4000-8000-000000000301";

const catalog = parseCatalog({
  items: [
    { id: lamp, name: "Desk Lamp · Slate", unit_price: "18500.0000", currency: "KZT", active: true, available_quantity: "8.0000", reserved_quantity: "1.0000", observed_at: "2026-11-15T10:40:00Z" },
    { id: chair, name: "Work Chair", unit_price: "64900.0000", currency: "KZT", active: true, available_quantity: "2.0000", reserved_quantity: "0.0000", observed_at: "2026-11-15T10:40:00Z" },
    { id: shelf, name: "Wall Shelf", unit_price: "12400.0000", currency: "KZT", active: true, available_quantity: "0.0000", reserved_quantity: "0.0000", observed_at: "2026-11-15T10:40:00Z" },
  ],
  counts: { all: 3, low: 1, out: 1 },
  low_stock_max: 2,
});

export const liveCatalog: CatalogRead = { mode: "REAL", query: "", status: "all", product: null, items: catalog.items, counts: catalog.counts, lowStockMax: catalog.low_stock_max, page: 1, hasMore: false };

export const liveCustomer: CustomerRead = { mode: "REAL", customer: parseCustomer({ id: amina, display_name: "Amina S.", version: 2 }) };

export const liveOrder: OrderRead = {
  mode: "REAL",
  order: parseOrder({
    id: "00000000-0000-4000-8000-000000000401",
    customer_id: amina,
    status: "NEEDS_ATTENTION",
    channel: "TELEGRAM",
    channel_connected: false,
    currency: "KZT",
    version: 2,
    created_at: "2026-11-15T10:40:00Z",
    delivery_reference: null,
    items: [{ id: "00000000-0000-4000-8000-000000000411", product_id: lamp, quantity: "1.0000", reserved_quantity: "0.0000", available_quantity: "0.0000", unit_price: "18500.0000", version: 1 }],
  }),
};

const summaries = [
  { id: firstConversation, customer_id: amina, customer_name: "Amina S.", channel: "WHATSAPP", status: "OPEN", last_message: "Yes, we have it: 8 in stock when last checked.", last_direction: "OUTBOUND", last_at: "2026-11-15T10:42:00Z", run_status: "SUCCEEDED", active_agent: "Consultant", outcome: "AUTONOMOUS_SUCCESS", version: 3, updated_at: "2026-11-15T10:42:00Z" },
  { id: "00000000-0000-4000-8000-000000000302", customer_id: mira, customer_name: "Mira K.", channel: "TELEGRAM", status: "ESCALATED", last_message: "Please confirm what happened to my reservation.", last_direction: "INBOUND", last_at: "2026-11-15T09:18:00Z", run_status: "WAITING_HUMAN", active_agent: "Support", outcome: "CONTROLLED_ESCALATION", version: 5, updated_at: "2026-11-15T09:18:00Z" },
  { id: "00000000-0000-4000-8000-000000000303", customer_id: dana, customer_name: "Dana R.", channel: "WHATSAPP", status: "OPEN", last_message: "I need help with the next step.", last_direction: "INBOUND", last_at: "2026-11-14T17:05:00Z", run_status: "FAILED", active_agent: "Consultant", outcome: "DEPENDENCY_FAILURE", version: 2, updated_at: "2026-11-14T17:05:00Z" },
];

export const liveConversations: ConversationsRead = {
  mode: "REAL",
  status: "",
  items: parseConversations({ items: summaries }),
  selected: parseConversationDetail({
    conversation: summaries[0],
    messages: [
      { id: "00000000-0000-4000-8000-000000000311", direction: "INBOUND", body: "Hi! Do you have the Slate desk lamp in stock?", status: "PROCESSED", created_at: "2026-11-15T10:41:00Z" },
      { id: "00000000-0000-4000-8000-000000000312", direction: "OUTBOUND", body: "Yes, we have it: 8 in stock when last checked. Would you like to order one?", status: "DELIVERED", created_at: "2026-11-15T10:42:00Z" },
    ],
    runs: [{ id: "00000000-0000-4000-8000-000000000321", status: "SUCCEEDED", active_agent: "Consultant", outcome: "AUTONOMOUS_SUCCESS", handoff_count: 0, mode: "ADAPTIVE_MULTI", routing_confidence: "HIGH", created_at: "2026-11-15T10:41:30Z" }],
  }),
};

const salesReport = (target: "CONFIRMED_ORDER_VALUE" | "CONFIRMED_ORDER_UNITS", values: readonly string[]) => parseSales({
  series: values.map((value, index) => ({ period: `2026-11-${String(index + 9).padStart(2, "0")}T00:00:00Z`, currency: "KZT", value })),
  target_definition: target,
  included_statuses: ["CONFIRMED"],
  event_timestamp: "orders.created_at",
  cutoff: "2026-11-16T00:00:00Z",
  as_of: "2026-11-15T12:00:00Z",
  granularity: "DAY",
  currency_scope: "PER_CURRENCY",
  product_id: null,
});

/** One week of daily sales, as the Reports dashboard reads it from GET /analytics/sales. */
export const liveSales: SalesHistory = salesHistoryFrom(
  salesReport("CONFIRMED_ORDER_VALUE", ["37000.0000", "18500.0000", "64900.0000", "12400.0000", "83400.0000", "30900.0000", "18500.0000"]),
  salesReport("CONFIRMED_ORDER_UNITS", ["2.0000", "1.0000", "4.0000", "1.0000", "5.0000", "2.0000", "1.0000"]),
);

/** Orders and top models for that week, as GET /analytics/breakdown returns them. */
export const liveBreakdown: SalesBreakdown = salesBreakdownFrom(parseSalesBreakdown({
  orders: 14,
  value: "265600.0000",
  average_check: "18971.4286",
  top_models: [
    { name: "Slate desk lamp", units: "8.0000", value: "148000.0000" },
    { name: "Oak chair", units: "4.0000", value: "83400.0000" },
    { name: "Wall shelf", units: "4.0000", value: "34200.0000" },
  ],
}));
