import type { NextRequest } from "next/server";
import { validationError } from "@/services/api/bffErrors";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

/** Product picker for the order form: GET /api/products?q=air+force+42 → up to 10 products on sale, by name. */
export async function GET(request: NextRequest) {
  const q = (request.nextUrl.searchParams.get("q") ?? "").trim();
  if (!q || q.length > 120) return validationError("A product name of 1-120 characters is required.");
  return bffJson(async (api) => {
    const page = await api.products(new URLSearchParams({ q, limit: "10" }));
    // Only what the picker shows: no codes or versions reach the browser.
    return { items: page.items.filter((product) => product.active).map(({ id, name, unit_price, currency }) => ({ id, name, unit_price, currency })) };
  });
}
