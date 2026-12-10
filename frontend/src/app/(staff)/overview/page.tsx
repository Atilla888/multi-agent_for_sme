import { getTranslations } from "next-intl/server";
import { PageHeader } from "@/components/layout/PageHeader";
import { StateNotice } from "@/components/ui";
import { loadHome, OverviewScreen, sampleHome, type HomeModel } from "@/features/overview";
import { fixtureReview } from "@/features/integration/serverScreens";
import { ApiError } from "@/services/api/client";
import { authenticatedReadApi } from "@/services/auth/server";

async function readHome(): Promise<HomeModel | null> {
  try {
    return await loadHome(await authenticatedReadApi());
  } catch (error) {
    if (!(error instanceof ApiError)) throw error; // Keeps Next.js redirects (expired session) working.
    return null;
  }
}

/** Home: the shop's own data; the design preview (no backend) shows a sample. */
export default async function OverviewPage({ searchParams }: { readonly searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  if (fixtureReview(await searchParams)) return <OverviewScreen model={sampleHome()} />;
  const model = await readHome();
  if (model) return <OverviewScreen model={model} />;
  const t = await getTranslations("overview");
  return <div className="page-stack overview"><PageHeader title={t("title")} /><StateNotice state="dependency-unavailable" title={t("unavailable.title")} description={t("unavailable.description")} /></div>;
}
