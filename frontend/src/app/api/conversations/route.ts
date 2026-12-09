import { NextRequest } from "next/server";
import { loadConversations } from "@/features/integration/adapters";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  return bffJson((api) => {
    const status = request.nextUrl.searchParams.get("status") ?? undefined;
    const channel = request.nextUrl.searchParams.get("channel") ?? undefined;
    const selected = request.nextUrl.searchParams.get("selected") || undefined;
    return loadConversations(api, { status, channel }, selected);
  });
}
