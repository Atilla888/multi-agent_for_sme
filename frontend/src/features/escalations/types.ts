import type { ChannelKey } from "@/components/ui/ChannelIcon";
import type { ProductState } from "@/types/states";

/** Why a sample case was opened; the Overview words it under escalations.reasons. */
export type EscalationReason = "reservationDecision" | "orderChangeBlocked" | "stockNotReserved";

/** A sample case for the Overview preview. Live screens use EscalationItem instead. */
export interface EscalationSummary {
  readonly id: string;
  readonly conversationId: string;
  readonly orderId?: string;
  readonly participant: string;
  readonly reasonKey: EscalationReason;
  /** The same reason in English, for screens that do not translate it yet. */
  readonly reason: string;
  /** A sample clock time such as "10:42", or "Yesterday", which the screen translates. */
  readonly time: `${number}:${number}` | "Yesterday";
  readonly state: ProductState;
}

/** One conversation where the assistant stopped and a person has to answer the customer. */
export interface EscalationItem {
  readonly conversationId: string;
  /** The customer's name as stored; null when the customer has not given one. */
  readonly customer: string | null;
  readonly channel: ChannelKey | null;
  readonly lastMessage: string | null;
  /** ISO 8601 time of the last message; null when there is none. */
  readonly lastAt: string | null;
}

/** An order nobody has confirmed or cancelled yet. */
export interface EscalationOrder {
  readonly id: string;
  /** The shop's own order number, when the order has one. */
  readonly number: string | null;
  readonly customer: string | null;
  readonly items: string;
  readonly total: number;
  readonly currency: string;
  readonly at: string;
}

export interface EscalationsScreenModel {
  /** "sample" only in local preview mode; the normal screen reads the store's conversations. */
  readonly mode: "live" | "sample";
  /** "unavailable" when the list could not be read; never shown as an empty list. */
  readonly state: "ready" | "unavailable";
  readonly items: readonly EscalationItem[];
  /** The newest orders that need a person; `orderCount` is how many there are in all. */
  readonly orders: readonly EscalationOrder[];
  readonly orderCount: number;
  /** ISO 8601 "now", so "today" and "yesterday" are decided the same way on every render. */
  readonly now: string;
}
