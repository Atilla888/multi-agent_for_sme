import { channelKey } from "@/components/ui/ChannelIcon";
import type { ConversationSummaryDto } from "@/services/api/reads";
import type { EscalationItem, EscalationsScreenModel } from "../types";

/** The part of the read API this screen needs: conversations filtered by status. */
export interface EscalationsReadApi {
  conversations(status?: string): Promise<ConversationSummaryDto[]>;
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

function millis(iso: string | null): number { return iso ? Date.parse(iso) || 0 : 0; }

/** Escalated conversations, newest first. Only status ESCALATED is shown, even if the API sends more. */
export async function loadEscalations(api: EscalationsReadApi, now = new Date()): Promise<EscalationsScreenModel> {
  const conversations = await api.conversations("ESCALATED");
  const items = conversations
    .filter((conversation) => conversation.status === "ESCALATED")
    .map(item)
    .sort((a, b) => millis(b.lastAt) - millis(a.lastAt));
  return { mode: "live", state: "ready", items, now: now.toISOString() };
}

export function unavailableEscalations(now = new Date()): EscalationsScreenModel {
  return { mode: "live", state: "unavailable", items: [], now: now.toISOString() };
}
