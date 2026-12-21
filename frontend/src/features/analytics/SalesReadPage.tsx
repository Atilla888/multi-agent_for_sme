import { ApiError } from "@/services/api/client";
import { authenticatedReadApi } from "@/services/auth/server";
import { ReadError } from "@/features/integration/components";
import { AskAnalystPanel } from "./components/AskAnalystPanel";
import { ForecastPanel } from "./components/ForecastPanel";
import { SalesDashboard } from "./components/SalesDashboard";
import { loadSalesDashboard } from "./loadSales";
import { parseRange } from "./salesModel";
import type { SalesDashboardModel } from "./types";

/** Live Reports: reads the shop's sales from the backend and draws the dashboard for the chosen period. */
export async function SalesReadPage({ query }: { readonly query: Record<string, string | string[] | undefined> }) {
  let model: SalesDashboardModel;
  try {
    model = await loadSalesDashboard(await authenticatedReadApi(), parseRange(query.range));
  } catch (error) {
    if (!(error instanceof ApiError)) throw error; // Keeps Next.js redirects (expired session) working.
    return <ReadError title="Analytics" error={error} />;
  }
  return <>
    <SalesDashboard model={model} />
    <div className="feature-page forecast-section"><ForecastPanel /><AskAnalystPanel /></div>
  </>;
}
