import { NextResponse } from "next/server";
import { ApiError } from "./client";
import { codeError } from "./bffErrors";
import type { ChannelCredentials, MessengerChannel } from "./reads";

const noStore = { "Cache-Control": "no-store" };

/** The longest key the page accepts; the backend applies the same limit. */
export const maxChannelField = 4096;

const pathNames: Readonly<Record<string, MessengerChannel>> = { telegram: "TELEGRAM", whatsapp: "WHATSAPP", instagram: "INSTAGRAM" };

/** "telegram" → "TELEGRAM"; anything outside the three messengers is null. */
export function channelFromPath(value: string): MessengerChannel | null {
  return Object.hasOwn(pathNames, value) ? pathNames[value] : null;
}

const fieldsOf: Readonly<Record<MessengerChannel, readonly string[]>> = {
  TELEGRAM: ["bot_token"],
  WHATSAPP: ["phone_number_id", "access_token", "app_secret"],
  INSTAGRAM: ["access_token", "app_secret"],
};

/**
 * Reads the channel's keys from the request: every field trimmed, none empty or longer than 4096
 * characters, nothing else passed on. The values are never logged or sent back.
 */
export async function readChannelBody(channel: MessengerChannel, request: Request): Promise<ChannelCredentials | NextResponse> {
  const value = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  if (!value || typeof value !== "object" || Array.isArray(value)) return codeError("VALIDATION_ERROR");
  const fields: Record<string, string> = {};
  for (const field of fieldsOf[channel]) {
    const raw = value[field];
    const text = typeof raw === "string" ? raw.trim() : "";
    if (!text) return codeError("EMPTY_FIELD");
    if (text.length > maxChannelField) return codeError("TOO_LONG");
    fields[field] = text;
  }
  return { channel, ...fields } as ChannelCredentials;
}

/** Codes the backend sends for channel connections; only the code is passed on, never the backend's text. */
export const channelErrorCodes = ["INVALID_TOKEN", "ALREADY_CONNECTED_ELSEWHERE", "CHANNEL_UNREACHABLE", "VALIDATION_ERROR"] as const;

function backendCode(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const data = body as Record<string, unknown>;
  const detail = data.detail && typeof data.detail === "object" ? data.detail as Record<string, unknown> : {};
  for (const candidate of [data.code, detail.code, data.detail]) {
    if (typeof candidate === "string" && (channelErrorCodes as readonly string[]).includes(candidate)) return candidate;
  }
  return null;
}

/**
 * Passes the backend's channel codes through (CHANNEL_UNREACHABLE comes as 502, so the generic 4xx
 * forwarding would lose it). Other failures fall through to bffJson's generic handling.
 */
export async function forwardChannelErrors(run: () => Promise<unknown>): Promise<unknown> {
  try {
    return await run();
  } catch (error) {
    if (error instanceof ApiError) {
      const code = backendCode(error.body);
      if (code) return NextResponse.json({ code }, { status: error.status || 502, headers: noStore });
    }
    throw error;
  }
}
