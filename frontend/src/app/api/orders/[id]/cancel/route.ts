import type { NextRequest } from "next/server";
import { settleOrder, type IdContext } from "@/services/api/bffOrders";

export const runtime = "nodejs";

/** Cancels an order and puts what was set aside back on sale. */
export async function POST(request: NextRequest, context: IdContext) {
  return settleOrder(request, context, (api, id, version) => api.cancelOrder(id, version));
}
