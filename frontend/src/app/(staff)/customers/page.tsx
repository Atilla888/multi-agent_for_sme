import { CustomersScreen, getCustomerFixtureScreen } from "@/features/customers";
import { CustomersReadPage, fixtureReview } from "@/features/integration/serverScreens";

export default async function CustomersPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  return fixtureReview(query) ? <CustomersScreen model={getCustomerFixtureScreen(query)} /> : <CustomersReadPage query={query} />;
}
