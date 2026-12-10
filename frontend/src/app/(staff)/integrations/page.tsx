import { getIntegrationsScreen, IntegrationsScreen, type IntegrationsScreenModel } from "@/features/administration";
import { fixtureReview } from "@/features/integration/serverScreens";
import { ApiError } from "@/services/api/client";
import { authenticatedReadApi, currentServerSession } from "@/services/auth/server";

type Query = Record<string, string | string[] | undefined>;

/** The shop's live channel state; only the owner gets the connect and disconnect forms. */
async function loadChannels(): Promise<IntegrationsScreenModel> {
  try {
    const [api, session] = await Promise.all([authenticatedReadApi(), currentServerSession()]);
    return { state: "ready", channels: await api.channels(), canManage: session?.identity.roles.includes("OWNER") ?? false };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error; // Keeps Next.js redirects (expired session) working.
    return { state: error.status === 403 ? "owner-only" : "unavailable" };
  }
}

export default async function IntegrationsPage({ searchParams }: { readonly searchParams: Promise<Query> }) {
  const query = await searchParams;
  return <IntegrationsScreen model={fixtureReview(query) ? getIntegrationsScreen() : await loadChannels()} />;
}
