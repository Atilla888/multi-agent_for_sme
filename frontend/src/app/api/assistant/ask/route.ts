import { NextRequest } from "next/server";
import { isLocale } from "@/i18n/locales";
import { forwardBackendErrors, validationError } from "@/services/api/bffErrors";
import { uuidPattern } from "@/services/auth/configuration";
import { bffJson } from "@/services/auth/server";

export const runtime = "nodejs";
export const maxDuration = 120;

/**
 * The owner asks about the open screen or the shop: POST { question, path, locale, thread_id? }.
 * The address only names the screen; the backend checks the owner and reads every figure itself.
 */
export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  const question = typeof body?.question === "string" ? body.question.trim() : "";
  const path = typeof body?.path === "string" && body.path.startsWith("/") ? body.path.slice(0, 1000) : "/";
  const locale = typeof body?.locale === "string" && isLocale(body.locale) ? body.locale : "ru";
  const threadId = typeof body?.thread_id === "string" && uuidPattern.test(body.thread_id) ? body.thread_id : undefined;
  if (!question || question.length > 1000) return validationError("A question of 1-1000 characters is required.");
  return bffJson(async (api) => forwardBackendErrors(() => api.askAssistant({ question, path, locale, ...(threadId ? { thread_id: threadId } : {}) })));
}
