import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";

export const runtime = "nodejs";

/** Telegram, WhatsApp and Instagram: whether each one is connected, and what the owner still has to paste into Meta. */
export async function GET() {
  return bffJson(async (api) => forwardBackendErrors(() => api.channels()));
}
