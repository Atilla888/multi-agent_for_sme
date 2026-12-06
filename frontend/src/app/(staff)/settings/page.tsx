import { getSettingsFixtureScreen, SettingsScreen } from "@/features/administration";
import { BusinessProfileCard } from "@/features/administration/profile/BusinessProfileCard";
import { profileMessage, type BusinessProfileModel } from "@/features/administration/profile/model";
import { fixtureReview } from "@/features/integration/serverScreens";
import { ApiError } from "@/services/api/client";
import { authenticatedReadApi, currentServerSession } from "@/services/auth/server";

type Query = Record<string, string | string[] | undefined>;

/** Live business profile for a signed-in owner; null profile in demo mode or when the read fails. */
async function loadProfile(query: Query): Promise<BusinessProfileModel> {
  const message = profileMessage(query.profile);
  if (fixtureReview(query)) return { profile: null, canEdit: false, message };
  try {
    const [api, session] = await Promise.all([authenticatedReadApi(), currentServerSession()]);
    return { profile: await api.business(), canEdit: session?.identity.roles.includes("OWNER") ?? false, message };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    return { profile: null, canEdit: false, message: message ?? "failed" };
  }
}

export default async function SettingsPage({ searchParams }: { readonly searchParams: Promise<Query> }) {
  const query = await searchParams;
  return <SettingsScreen model={getSettingsFixtureScreen(query)} profile={<BusinessProfileCard model={await loadProfile(query)} />} />;
}
