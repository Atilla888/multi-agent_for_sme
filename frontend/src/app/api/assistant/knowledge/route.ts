import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";

export const runtime = "nodejs";

/** Counts behind the "Your assistant knows…" line. */
export async function GET() {
  return bffJson(async (api) => forwardBackendErrors(() => api.assistantKnowledge()));
}
