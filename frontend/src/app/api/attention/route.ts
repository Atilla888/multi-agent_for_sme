import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";

export const runtime = "nodejs";

/** How many conversations and orders wait for a person: { conversations, orders, total }. */
export async function GET() {
  return bffJson(async (api) => forwardBackendErrors(() => api.attention()));
}
