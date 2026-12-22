import { getSettingsScreen, SettingsScreen } from "@/features/administration";
import { BusinessProfileCard } from "@/features/administration/profile/BusinessProfileCard";
import { ProfileNameCard } from "@/features/administration/profile/ProfileNameCard";
import { profileMessage, type BusinessProfileModel, type ProfileNameModel } from "@/features/administration/profile/model";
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

/** The signed-in person's own name. Demo mode shows the form but cannot save. */
async function loadPerson(query: Query): Promise<ProfileNameModel> {
  const message = profileMessage(query.me);
  const session = fixtureReview(query) ? null : await currentServerSession();
  const member = session?.identity.roles.some((role) => role === "OWNER" || role === "OPERATOR") ?? false;
  return { name: session?.identity.displayName ?? null, canEdit: member, message };
}

export default async function SettingsPage({ searchParams }: { readonly searchParams: Promise<Query> }) {
  const query = await searchParams;
  const [person, business] = await Promise.all([loadPerson(query), loadProfile(query)]);
  return <SettingsScreen model={getSettingsScreen()} profile={<><ProfileNameCard model={person} /><BusinessProfileCard model={business} /></>} />;
}
