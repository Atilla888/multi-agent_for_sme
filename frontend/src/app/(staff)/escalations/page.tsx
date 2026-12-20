import { EscalationsScreen, getEscalationsFixtureScreen, loadEscalations, unavailableEscalations } from "@/features/escalations";
import { fixtureReview } from "@/features/integration/serverScreens";
import { ApiError } from "@/services/api/client";
import { authenticatedReadApi } from "@/services/auth/server";

type Query = Record<string, string | string[] | undefined>;

/** Conversations the assistant handed to a person, read from the store. Sample list only in local preview mode. */
export default async function EscalationsPage({ searchParams }: { readonly searchParams: Promise<Query> }) {
  const query = await searchParams;
  if (fixtureReview(query)) return <EscalationsScreen model={getEscalationsFixtureScreen(Array.isArray(query.scenario) ? query.scenario[0] : query.scenario)} />;
  return <EscalationsScreen model={await loadLive()} />;
}

async function loadLive() {
  try {
    return await loadEscalations(await authenticatedReadApi());
  } catch (error) {
    if (!(error instanceof ApiError)) throw error; // Keeps Next.js redirect signals (e.g. sign-in).
    return unavailableEscalations();
  }
}
