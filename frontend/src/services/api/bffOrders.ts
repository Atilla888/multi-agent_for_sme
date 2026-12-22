import type { NextRequest } from "next/server";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";
import { codeError, forwardBackendErrors, validationError } from "./bffErrors";
import type { readApi } from "./reads";

export type IdContext = { readonly params: Promise<{ readonly id: string }> };

/** Runs a staff decision on an order with the version that was on the person's screen. */
export function settleOrder(request: NextRequest, context: IdContext, write: (api: ReturnType<typeof readApi>, id: string, version: number) => Promise<unknown>) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!uuidPattern.test(id)) return codeError("NOT_FOUND", 404);
    const version = ((await request.json().catch(() => null)) as { version?: unknown } | null)?.version;
    if (typeof version !== "number" || !Number.isSafeInteger(version) || version < 1) return validationError("The order version is required.");
    return forwardBackendErrors(() => write(api, id, version));
  });
}
