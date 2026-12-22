import type { NextRequest } from "next/server";
import { settleOrder, type IdContext } from "@/services/api/bffOrders";

export const runtime = "nodejs";

/** Confirms an order and sets its products aside. */
export async function POST(request: NextRequest, context: IdContext) {
  return settleOrder(request, context, (api, id, version) => api.confirmOrder(id, version));
}
