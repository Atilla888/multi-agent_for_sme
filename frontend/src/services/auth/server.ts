import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { NextResponse } from "next/server";
import { ApiError, createApiClient } from "@/services/api/client";
import { readApi, writeApi } from "@/services/api/reads";
import { oidcEnvironment, safeReturnTo } from "./configuration";
import { sessionCookie, sessions } from "./store";
import { localPreviewEnabled, localPreviewIdentity } from "./localPreview";
import type { AuthAdapter } from "./contracts";

/** Dev mode without Keycloak: `npm run dev` + DEV_AUTH_TOKEN (the backend must have the same token). */
function devAuthToken(): string | null {
  return process.env.NODE_ENV !== "production" && process.env.DEV_AUTH_TOKEN ? process.env.DEV_AUTH_TOKEN : null;
}

async function devServerSession() {
  const token = devAuthToken()!;
  const env = oidcEnvironment();
  const me = await readApi(createApiClient({ baseUrl: env.backendUrl, businessId: env.businessId, getAccessToken: async () => token })).me();
  return {
    accessToken: token,
    idToken: "",
    identity: { subject: me.subject, displayName: me.display_name, roles: [me.role], activeBusinessId: env.businessId, businessName: me.business_name, expiresAt: "2099-01-01T00:00:00.000Z" },
  };
}

export const currentServerSession = cache(async () => {
  if (devAuthToken()) return devServerSession();
  const cookieStore = await cookies();
  const id = cookieStore.get(sessionCookie)?.value;
  const session = sessions.get(id);
  if (!session) return null;
  const env = oidcEnvironment();
  try {
    const api = readApi(createApiClient({ baseUrl: env.backendUrl, businessId: env.businessId, getAccessToken: async () => session.accessToken }));
    const me = await api.me();
    if (me.subject !== session.identity.subject || me.business_id !== env.businessId) { sessions.take(id); return null; }
    return { ...session, identity: { ...session.identity, roles: [me.role], displayName: me.display_name, businessName: me.business_name } };
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) { sessions.take(id); return null; }
    throw error;
  }
});

export const serverAuthAdapter: AuthAdapter = {
  async getSession() { return localPreviewEnabled() ? localPreviewIdentity : (await currentServerSession())?.identity ?? null; },
  async beginLogin(returnTo) { redirect(`/api/auth/login?returnTo=${encodeURIComponent(safeReturnTo(returnTo))}`); },
  async logout() { const store = await cookies(); sessions.take(store.get(sessionCookie)?.value); store.delete(sessionCookie); },
};

export async function authenticatedSessionApi() {
  const session = await currentServerSession();
  if (!session) return null;
  const env = oidcEnvironment();
  return readApi(createApiClient({ baseUrl: env.backendUrl, businessId: env.businessId, getAccessToken: async () => session.accessToken }));
}

export async function authenticatedWriteApi() {
  const session = await currentServerSession();
  if (!session) redirect("/login?state=session-expired");
  const env = oidcEnvironment();
  return writeApi(createApiClient({ baseUrl: env.backendUrl, businessId: env.businessId, getAccessToken: async () => session.accessToken }));
}

export async function authenticatedReadApi() {
  const api = await authenticatedSessionApi();
  if (!api) redirect("/login?state=session-expired");
  return api;
}

export async function bffJson(
  run: (api: ReturnType<typeof readApi>) => Promise<NextResponse | unknown>,
) {
  try {
    const api = await authenticatedSessionApi();
    if (!api) {
      return NextResponse.json({ code: "UNAUTHENTICATED" }, { status: 401, headers: { "Cache-Control": "no-store" } });
    }
    const result = await run(api);
    return result instanceof NextResponse
      ? result
      : NextResponse.json(result, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    if (error instanceof ApiError) {
      return NextResponse.json(
        { code: error.kind, message: error.message, requestId: error.requestId },
        { status: error.status || 503, headers: { "Cache-Control": "no-store" } },
      );
    }
    return NextResponse.json({ code: "DEPENDENCY_UNAVAILABLE" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
