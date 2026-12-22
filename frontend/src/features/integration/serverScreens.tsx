import { authenticatedReadApi } from "@/services/auth/server";
import { localPreviewEnabled } from "@/services/auth/localPreview";
import { ApiError } from "@/services/api/client";
import { loadCatalog, loadConversations, loadCustomer, loadCustomers, loadOrder, loadOrders, type Query } from "./adapters";
import { AssistantKnowledgeOwnerOnly, AssistantKnowledgeScreen } from "./knowledge/AssistantKnowledgeScreen";
import { ReadError, RealCatalogScreen, RealConversationsScreen, RealCustomerScreen, RealCustomersScreen, RealOrderScreen, RealOrdersScreen } from "./components";

export function fixtureReview(query: Query) { return localPreviewEnabled() || (process.env.P5I_ENABLE_FIXTURE_REVIEW === "true" && query.mode === "fixture"); }
async function attempt<T>(read: () => Promise<T>): Promise<{ data: T; error?: never } | { error: ApiError; data?: never }> {
  try { return { data: await read() }; } catch (error) { if (!(error instanceof ApiError)) throw error; return { error }; }
}
export async function ProductsReadPage({ query }: { readonly query: Query }) { const result = await attempt(async () => loadCatalog(await authenticatedReadApi(), query)); return result.error ? <ReadError title="Products" error={result.error} /> : <RealCatalogScreen model={result.data} />; }
export async function CustomersReadPage({ query }: { readonly query: Query }) { const result = await attempt(async () => loadCustomers(await authenticatedReadApi(), query)); return result.error ? <ReadError title="Customers" error={result.error} /> : <RealCustomersScreen model={result.data} />; }
export async function CustomerReadPage({ id }: { readonly id: string }) { const result = await attempt(async () => loadCustomer(await authenticatedReadApi(), id)); return result.error ? <ReadError title="Customer" error={result.error} /> : <RealCustomerScreen model={result.data} />; }
export async function OrdersReadPage({ query }: { readonly query: Query }) { const result = await attempt(async () => loadOrders(await authenticatedReadApi(), query)); return result.error ? <ReadError title="Orders" error={result.error} /> : <RealOrdersScreen model={result.data} />; }
export async function OrderReadPage({ id }: { readonly id: string }) { const result = await attempt(async () => loadOrder(await authenticatedReadApi(), id)); return result.error ? <ReadError title="Order" error={result.error} /> : <RealOrderScreen model={result.data} />; }
export async function ConversationsReadPage({ query, id }: { readonly query: Query; readonly id?: string }) { const result = await attempt(async () => loadConversations(await authenticatedReadApi(), query, id)); return result.error ? <ReadError title="Inbox" error={result.error} /> : <RealConversationsScreen model={result.data} />; }
/**
 * Owner page "What your assistant knows". Each part loads on its own: a part the backend cannot give
 * (e.g. while it is being updated) shows a calm notice instead of failing the page. Non-owners get a
 * plain "owner only" notice.
 */
export async function DocumentsReadPage() {
  const api = await authenticatedReadApi();
  const [knowledge, imports, rules] = await Promise.all([attempt(api.assistantKnowledge), attempt(api.imports), attempt(api.rules)]);
  if ([knowledge, imports, rules].some((part) => part.error?.status === 403)) return <AssistantKnowledgeOwnerOnly />;
  return <AssistantKnowledgeScreen model={{ knowledge: knowledge.data ?? null, imports: imports.data ?? null, rules: rules.data ?? null }} />;
}
