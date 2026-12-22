import { answeredPresets, rulePresets } from "@/features/integration/knowledge/presets";
import { loadSalesHistory } from "@/features/analytics/loadSales";
import { addDays } from "@/features/analytics/salesModel";
import type { ConversationSummaryDto, OrderSummaryDto, readApi } from "@/services/api/reads";

/** What the owner sees first: is the assistant set up, what needs them, how sales are going, the latest orders. */
export interface HomeModel {
  readonly source: "live" | "sample";
  readonly setup: {
    readonly products: number;
    readonly inStock: number;
    readonly stockUpdatedAt: string | null;
    readonly answered: number;
    readonly questions: number;
    /** At least one messenger (Telegram, WhatsApp or Instagram) is connected. */
    readonly channelWorks: boolean;
  };
  /** True totals of what waits for a person, whatever its date, with the newest few of each. */
  readonly attention: {
    readonly conversationCount: number;
    readonly orderCount: number;
    readonly conversations: readonly HomeConversation[];
    readonly orders: readonly HomeAttentionOrder[];
  };
  /** The last 30 days that have sales, ending on the latest sale; null before the first sale. */
  readonly sales: { readonly from: string; readonly to: string; readonly revenue: number; readonly units: number; readonly currency: string } | null;
  readonly recentOrders: readonly HomeOrder[];
}

export interface HomeConversation {
  readonly id: string;
  readonly customer: string | null;
  readonly channel: ConversationSummaryDto["channel"];
  readonly lastMessage: string | null;
  readonly at: string | null;
}

export interface HomeAttentionOrder {
  readonly id: string;
  /** The shop's own order number, when the order has one. */
  readonly number: string | null;
  readonly customer: string | null;
  readonly at: string;
  readonly total: number;
  readonly currency: string;
}

export interface HomeOrder {
  readonly id: string;
  readonly at: string;
  readonly customer: string | null;
  readonly items: string;
  readonly total: number;
  readonly currency: string;
  readonly status: OrderSummaryDto["status"];
}

type HomeApi = Pick<ReturnType<typeof readApi>, "assistantKnowledge" | "rules" | "attention" | "conversations" | "orders" | "sales" | "channels">;

/** How many conversations and how many orders Home shows before "all". */
const shownPerKind = 3;

export function setupDone(setup: HomeModel["setup"]): boolean {
  return setup.products > 0 && setup.answered >= setup.questions && setup.channelWorks;
}

/** Reads everything for the home screen in parallel; each part is plain data the screen only formats. */
export async function loadHome(api: HomeApi, now: Date = new Date()): Promise<HomeModel> {
  const [knowledge, rules, waiting, escalated, waitingOrders, orders, history, channelWorks] = await Promise.all([
    api.assistantKnowledge(), api.rules(), api.attention(), api.conversations("ESCALATED"), api.orders(new URLSearchParams({ status: "NEEDS_ATTENTION", limit: String(shownPerKind) })), api.orders(new URLSearchParams({ limit: "5" })), loadSalesHistory(api, now),
    // A failed channel read only leaves the step open; it never breaks Home.
    api.channels().then((channels) => channels.items.some((item) => item.connected), () => false),
  ]);
  const last = history.days.at(-1)?.day ?? null;
  const from = last ? addDays(last, -29) : null;
  const window = last && from ? history.days.filter((day) => day.day >= from) : [];
  return {
    source: "live",
    setup: {
      products: knowledge.products, inStock: knowledge.in_stock, stockUpdatedAt: knowledge.stock_updated_at,
      answered: answeredPresets(rules.map((rule) => rule.question)), questions: rulePresets.length,
      channelWorks,
    },
    attention: {
      conversationCount: waiting.conversations, orderCount: waiting.orders,
      conversations: escalated.slice(0, shownPerKind).map(conversationRow),
      orders: waitingOrders.items.slice(0, shownPerKind).map((order) => ({
        id: order.id, number: order.delivery_reference, customer: order.customer_name, at: order.created_at, total: Number(order.total_amount), currency: order.currency,
      })),
    },
    sales: last && from ? { from, to: last, currency: history.currency, revenue: sum(window, "revenue"), units: sum(window, "units") } : null,
    recentOrders: orders.items.slice(0, 5).map((order) => ({
      id: order.id, at: order.created_at, customer: order.customer_name, items: order.item_summary,
      total: Number(order.total_amount), currency: order.currency, status: order.status,
    })),
  };
}

function conversationRow(item: ConversationSummaryDto): HomeConversation {
  return { id: item.id, customer: item.customer_name, channel: item.channel, lastMessage: item.last_message, at: item.last_at ?? item.updated_at };
}

function sum<T extends Record<K, number>, K extends string>(rows: readonly T[], key: K): number {
  return rows.reduce((total, row) => total + row[key], 0);
}

/** Sample home for the design preview (no backend). */
export function sampleHome(): HomeModel {
  return {
    source: "sample",
    setup: { products: 1089, inStock: 898, stockUpdatedAt: "2026-12-10T07:22:00Z", answered: 5, questions: 7, channelWorks: false },
    attention: {
      conversationCount: 1, orderCount: 1,
      conversations: [{ id: "00000000-0000-4000-8000-000000000101", customer: "Айгерим", channel: "TELEGRAM", lastMessage: "Можно обменять 42 на 43?", at: "2026-12-10T09:15:00Z" }],
      orders: [{ id: "00000000-0000-4000-8000-000000000202", number: "1048", customer: "Нурлан", at: "2026-12-09T11:20:00Z", total: 125_000, currency: "KZT" }],
    },
    sales: { from: "2026-11-11", to: "2026-12-10", revenue: 118_450_000, units: 1720, currency: "KZT" },
    recentOrders: [{ id: "00000000-0000-4000-8000-000000000201", at: "2026-12-10T08:40:00Z", customer: "Данияр", items: "Nike Air Force 1 '07, белый, размер 43", total: 67_400, currency: "KZT", status: "CONFIRMED" }],
  };
}
