import { NextRequest, NextResponse } from "next/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";
export const maxDuration = 120;

/** The owner asks the Analytics agent: POST /api/analytics/ask { question }. Owner only (checked by the backend). */
export async function POST(request: NextRequest) {
  const payload = (await request.json().catch(() => null)) as { question?: unknown; fresh?: unknown } | null;
  const question = typeof payload?.question === "string" ? payload.question.trim() : "";
  if (!question || question.length > 1000) {
    return NextResponse.json({ code: "VALIDATION_ERROR", message: "A question of 1-1000 characters is required." }, { status: 422, headers: { "Cache-Control": "no-store" } });
  }
  return bffJson(async (api) => forwardBackendErrors(() => api.askAnalyst(question, payload?.fresh === true)));
}
