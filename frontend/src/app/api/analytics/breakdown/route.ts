import type { NextRequest } from "next/server";
import { forwardBackendErrors, validationError } from "@/services/api/bffErrors";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

function instant(value: string | null): string | null {
  return value && value.length <= 40 && Number.isFinite(Date.parse(value)) ? value : null;
}

/** Orders, average check and best-selling models for [start, end): GET /api/analytics/breakdown?start=…&end=…&limit=10. */
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const start = instant(params.get("start"));
  const end = instant(params.get("end"));
  const limit = Number(params.get("limit") ?? "10");
  if (!start || !end || Date.parse(start) >= Date.parse(end)) return validationError("A start before the end is required.");
  if (!Number.isInteger(limit) || limit < 1 || limit > 50) return validationError("Limit must be 1-50.");
  return bffJson(async (api) => forwardBackendErrors(() => api.salesBreakdown(new URLSearchParams({ start, end, limit: String(limit) }))));
}
