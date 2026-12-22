import { channelKey } from "@/components/ui/ChannelIcon";
import type { AttentionDto, ConversationSummaryDto, OrderPageDto, OrderSummaryDto } from "@/services/api/reads";
import type { EscalationItem, EscalationOrder, EscalationsScreenModel } from "../types";

/** The part of the read API this screen needs: conversations and orders filtered by status, and their totals. */
export interface EscalationsReadApi {
  conversations(status?: string): Promise<ConversationSummaryDto[]>;
  orders(query?: URLSearchParams): Promise<OrderPageDto>;
  attention(): Promise<AttentionDto>;
}

function item(conversation: ConversationSummaryDto): EscalationItem {
  return {
    conversationId: conversation.id,
    customer: conversation.customer_name?.trim() || null,
    channel: channelKey(conversation.channel),
    lastMessage: conversation.last_message?.trim() || null,
    lastAt: conversation.last_at ?? conversation.updated_at,
  };
}

function orderRow(order: OrderSummaryDto): EscalationOrder {
  return {
    id: order.id, number: order.delivery_reference?.trim() || null, customer: order.customer_name?.trim() || null, items: order.item_summary,
    total: Number(order.total_amount), currency: order.currency, at: order.created_at,
  };
}

/** Orders shown here; the rest are one link away in the orders list. */
const orderLimit = 20;

function millis(iso: string | null): number { return iso ? Date.parse(iso) || 0 : 0; }

/** Escalated conversations and orders that need a person, newest first and without a date limit. Only status ESCALATED is shown, even if the API sends more. */
export async function loadEscalations(api: EscalationsReadApi, now = new Date()): Promise<EscalationsScreenModel> {
  const [conversations, orders, waiting] = await Promise.all([
    api.conversations("ESCALATED"), api.orders(new URLSearchParams({ status: "NEEDS_ATTENTION", limit: String(orderLimit) })), api.attention(),
  ]);
  const items = conversations
    .filter((conversation) => conversation.status === "ESCALATED")
    .map(item)
    .sort((a, b) => millis(b.lastAt) - millis(a.lastAt));
  return { mode: "live", state: "ready", items, orders: orders.items.map(orderRow), orderCount: waiting.orders, now: now.toISOString() };
}

export function unavailableEscalations(now = new Date()): EscalationsScreenModel {
  return { mode: "live", state: "unavailable", items: [], orders: [], orderCount: 0, now: now.toISOString() };
}
