import type { OrderDto, OrderItemDto } from "@/services/api/reads";

/** What the stock says about one order line. "unknown" is a stock nobody recorded, which is not the same as zero. */
export interface LineStock {
  readonly kind: "reserved" | "enough" | "partly" | "none" | "unknown";
  /** Still to set aside for this order. */
  readonly needed: number;
  readonly available: number;
}

export function lineStock(item: OrderItemDto): LineStock {
  const needed = Number(item.quantity) - Number(item.reserved_quantity);
  const available = Number(item.available_quantity ?? 0);
  if (needed <= 0) return { kind: "reserved", needed: 0, available };
  if (item.available_quantity === null) return { kind: "unknown", needed, available };
  if (available >= needed) return { kind: "enough", needed, available };
  return { kind: available > 0 ? "partly" : "none", needed, available };
}

/** Lines that keep the order from being confirmed; the server applies the same rule when it reserves. */
export function shortLines(order: Pick<OrderDto, "items">): readonly OrderItemDto[] {
  return order.items.filter((item) => !["reserved", "enough"].includes(lineStock(item).kind));
}

/** Only an order nobody has settled can be confirmed or cancelled. */
export function awaitsDecision(order: Pick<OrderDto, "status">): boolean {
  return order.status === "NEEDS_ATTENTION" || order.status === "CREATED";
}
