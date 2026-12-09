import { NextRequest, NextResponse } from "next/server";
import { ApiError } from "@/services/api/client";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  return bffJson(async (api) => {
    const payload = (await request.json().catch(() => null)) as {
      customer_id?: unknown;
      items?: unknown;
      reserve_inventory?: unknown;
    } | null;
    const customerId = typeof payload?.customer_id === "string" ? payload.customer_id : "";
    if (!uuidPattern.test(customerId) || !Array.isArray(payload?.items) || payload.items.length === 0) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Customer and at least one item are required." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    const items = payload.items.map((item) => {
      const entry = (item ?? {}) as { product_id?: unknown; quantity?: unknown };
      const productId = typeof entry.product_id === "string" ? entry.product_id : "";
      const quantity = typeof entry.quantity === "string" ? entry.quantity.trim() : "";
      if (!uuidPattern.test(productId) || !quantity) {
        throw new ApiError("Invalid order line.", 422, null);
      }
      return { product_id: productId, quantity };
    });
    return api.createOrder({
      customer_id: customerId,
      items,
      reserve_inventory: payload.reserve_inventory !== false,
    });
  });
}
