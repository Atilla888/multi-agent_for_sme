import { demoSalesDashboard, parseRange, SalesDashboard } from "@/features/analytics";
import { SalesReadPage } from "@/features/analytics/SalesReadPage";
import { fixtureReview } from "@/features/integration/serverScreens";

export default async function AnalyticsPage({ searchParams }: { readonly searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  return fixtureReview(query)
    ? <SalesDashboard model={demoSalesDashboard(parseRange(query.range))} />
    : <SalesReadPage query={query} />;
}
