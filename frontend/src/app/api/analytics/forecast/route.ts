import type { NextRequest } from "next/server";
import { forwardBackendErrors, validationError } from "@/services/api/bffErrors";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

const targets = new Set(["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]);

/** The trained model's sales forecast: GET /api/analytics/forecast?horizon=7|14&target=CONFIRMED_ORDER_UNITS|CONFIRMED_ORDER_VALUE. */
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const horizon = params.get("horizon") ?? "14";
  const target = params.get("target") ?? "CONFIRMED_ORDER_UNITS";
  if (!["7", "14"].includes(horizon)) return validationError("Horizon must be 7 or 14 days.");
  if (!targets.has(target)) return validationError("Unknown forecast target.");
  return bffJson(async (api) => forwardBackendErrors(() => api.salesForecast(new URLSearchParams({ horizon, target }))));
}
