import type { NextRequest } from "next/server";
import { codeError, forwardBackendErrors } from "@/services/api/bffErrors";
import type { IdContext } from "@/services/api/bffOrders";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";

/** Opens the customer's conversation, creating it when there is none. Sends nothing. */
export async function POST(_request: NextRequest, context: IdContext) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!uuidPattern.test(id)) return codeError("NOT_FOUND", 404);
    return forwardBackendErrors(() => api.openConversation(id));
  });
}
