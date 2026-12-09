import { NextRequest, NextResponse } from "next/server";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

export async function POST(
  request: NextRequest,
  context: { readonly params: Promise<{ readonly id: string }> },
) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!uuidPattern.test(id)) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Invalid conversation ID." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    const payload = (await request.json().catch(() => null)) as { body?: unknown } | null;
    const body = typeof payload?.body === "string" ? payload.body.trim() : "";
    if (!body || body.length > 2000) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Reply text is required." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    return api.replyConversation(id, body);
  });
}

export async function DELETE(
  _request: NextRequest,
  context: { readonly params: Promise<{ readonly id: string }> },
) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!uuidPattern.test(id)) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Invalid conversation ID." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    return api.clearConversationMessages(id);
  });
}
