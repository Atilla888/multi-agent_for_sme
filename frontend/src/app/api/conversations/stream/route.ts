import { NextRequest, NextResponse } from "next/server";
import { oidcEnvironment } from "@/services/auth/configuration";
import { currentServerSession } from "@/services/auth/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const session = await currentServerSession();
  if (!session) {
    return NextResponse.json(
      { code: "UNAUTHENTICATED" },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }
  const env = oidcEnvironment();
  try {
    const upstream = await fetch(`${env.backendUrl}/conversations/stream`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${session.accessToken}`,
        "X-Business-ID": env.businessId,
        Accept: "text/event-stream",
      },
      cache: "no-store",
      signal: request.signal,
    });
    if (!upstream.ok || !upstream.body) {
      return NextResponse.json(
        { code: "DEPENDENCY_UNAVAILABLE" },
        { status: upstream.status || 503, headers: { "Cache-Control": "no-store" } },
      );
    }
    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return NextResponse.json(
      { code: "DEPENDENCY_UNAVAILABLE" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
