import { NextRequest, NextResponse } from "next/server";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

export async function PATCH(
  request: NextRequest,
  context: { readonly params: Promise<{ readonly id: string; readonly messageId: string }> },
) {
  return bffJson(async (api) => {
    const { id, messageId } = await context.params;
    if (!uuidPattern.test(id) || !uuidPattern.test(messageId)) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Invalid conversation or message ID." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    const payload = (await request.json().catch(() => null)) as {
      body?: unknown;
      notify_whatsapp?: unknown;
    } | null;
    const body = typeof payload?.body === "string" ? payload.body.trim() : "";
    if (!body || body.length > 2000) {
      return NextResponse.json(
        { code: "VALIDATION_ERROR", message: "Message text is required." },
        { status: 422, headers: { "Cache-Control": "no-store" } },
      );
    }
    const notifyWhatsapp = payload?.notify_whatsapp !== false;
    return api.editConversationMessage(id, messageId, body, notifyWhatsapp);
  });
}
