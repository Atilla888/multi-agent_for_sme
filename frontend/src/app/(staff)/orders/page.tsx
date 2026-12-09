import { getOrdersFixtureScreen, OrdersScreen } from "@/features/orders";
import { fixtureReview, OrdersReadPage } from "@/features/integration/serverScreens";

export default async function OrdersPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  return fixtureReview(query) ? <OrdersScreen model={getOrdersFixtureScreen(query)} /> : <OrdersReadPage query={query} />;
}
