import { escalations } from "@/i18n/messages/escalations";
import type { EscalationItem, EscalationOrder, EscalationSummary } from "../types";

/** A sample case with its reason worded in English too, for screens that do not translate it yet. */
function summary(item: Omit<EscalationSummary, "reason">): EscalationSummary {
  return { ...item, reason: escalations.en.reasons[item.reasonKey] };
}

/** Sample cases for the Overview preview. */
export const demoEscalationQueue: readonly EscalationSummary[] = [
  summary({ id: "ESC-204", conversationId: "c-42", orderId: "ORD-1042", participant: "Amina S.", reasonKey: "reservationDecision", time: "10:42", state: "waiting-human" }),
  summary({ id: "ESC-205", conversationId: "c-43", participant: "Mira K.", reasonKey: "orderChangeBlocked", time: "09:18", state: "restricted" }),
  summary({ id: "ESC-206", conversationId: "c-44", orderId: "ORD-1090", participant: "Dana R.", reasonKey: "stockNotReserved", time: "Yesterday", state: "known-failure" }),
];

/** Sample conversations for local preview mode only (no backend). */
export const demoEscalationItems: readonly EscalationItem[] = [
  { conversationId: "c-42", customer: "Amina S.", channel: "INSTAGRAM", lastMessage: "Can I still get the white ones in size 39?", lastAt: "2026-10-14T10:42:00+05:00" },
  { conversationId: "c-43", customer: "Mira K.", channel: "TELEGRAM", lastMessage: "I'd like to change the delivery address.", lastAt: "2026-10-14T09:18:00+05:00" },
  { conversationId: "c-44", customer: null, channel: "WEB", lastMessage: null, lastAt: "2026-10-13T18:05:00+05:00" },
];

export const demoEscalationOrders: readonly EscalationOrder[] = [
  { id: "ORD-1044", number: "1044", customer: "Mira K.", items: "Work Chair × 1", total: 64_900, currency: "KZT", at: "2026-10-13T16:20:00+05:00" },
];
