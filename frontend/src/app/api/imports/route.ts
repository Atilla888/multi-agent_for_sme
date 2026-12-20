import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";

export const runtime = "nodejs";

/** Recent table uploads, newest first. */
export async function GET() {
  return bffJson(async (api) => forwardBackendErrors(async () => ({ items: await api.imports() })));
}
