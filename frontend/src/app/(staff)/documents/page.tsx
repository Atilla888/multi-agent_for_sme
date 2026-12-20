import { DocumentsScreen, getDocumentsFixtureScreen } from "@/features/documents";
import { DocumentsReadPage, fixtureReview } from "@/features/integration/serverScreens";

export default async function DocumentsPage({ searchParams }: { readonly searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  return fixtureReview(query) ? <DocumentsScreen model={getDocumentsFixtureScreen(query)} /> : <DocumentsReadPage />;
}
