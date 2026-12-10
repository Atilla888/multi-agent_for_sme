import { messengerChannels, type ChannelsDto, type ChannelStatusDto, type MessengerChannel } from "@/services/api/reads";

/** The three cards in a fixed order; a channel the backend left out is shown as not connected. */
export function orderedChannels(channels: ChannelsDto): ChannelStatusDto[] {
  return messengerChannels.map((channel) => channels.items.find((item) => item.channel === channel)
    ?? { channel, connected: false, account: null, connected_at: null, last_message_at: null, setup: null });
}

/** One key the owner pastes. `meta` labels are written exactly as in Meta's English dashboard, where the owner copies them from. */
export interface ChannelField {
  readonly name: string;
  readonly label: { readonly words: string } | { readonly meta: string };
}

export const channelFields: Readonly<Record<MessengerChannel, readonly ChannelField[]>> = {
  TELEGRAM: [{ name: "bot_token", label: { words: "fields.botToken" } }],
  WHATSAPP: [
    { name: "phone_number_id", label: { meta: "Phone number ID" } },
    { name: "access_token", label: { words: "fields.accessToken" } },
    { name: "app_secret", label: { meta: "App secret" } },
  ],
  INSTAGRAM: [
    { name: "access_token", label: { words: "fields.accessToken" } },
    { name: "app_secret", label: { meta: "App secret" } },
  ],
};

/** "How to get the key" steps per channel (message keys under integrations.steps.<CHANNEL>). */
export const keySteps: Readonly<Record<MessengerChannel, readonly string[]>> = {
  TELEGRAM: ["open", "newbot", "name", "copy"],
  WHATSAPP: ["app", "phoneId", "token", "secret"],
  INSTAGRAM: ["professional", "product", "token", "secret"],
};

/** "Last step — in Meta" steps (integrations.meta.steps.<CHANNEL>). */
export const metaSteps: Readonly<Record<Exclude<MessengerChannel, "TELEGRAM">, readonly string[]>> = {
  WHATSAPP: ["open", "paste", "save", "subscribe"],
  INSTAGRAM: ["open", "paste", "save", "subscribe"],
};

export const channelErrorCodes = [
  "INVALID_TOKEN", "ALREADY_CONNECTED_ELSEWHERE", "CHANNEL_UNREACHABLE", "VALIDATION_ERROR", "EMPTY_FIELD", "TOO_LONG",
  "OWNER_ONLY", "SESSION_ENDED", "UNAVAILABLE",
] as const;
export type ChannelErrorCode = (typeof channelErrorCodes)[number];

/** Turns a failed /api/channels answer into one of the page's plain error codes. */
export function channelError(status: number, body: unknown): ChannelErrorCode {
  const data = body && typeof body === "object" ? body as Record<string, unknown> : {};
  const detail = data.detail && typeof data.detail === "object" ? data.detail as Record<string, unknown> : {};
  for (const candidate of [data.code, detail.code, data.detail]) {
    if (typeof candidate === "string" && (channelErrorCodes as readonly string[]).includes(candidate)) return candidate as ChannelErrorCode;
  }
  if (status === 401) return "SESSION_ENDED";
  if (status === 403) return "OWNER_ONLY";
  if (status === 409) return "ALREADY_CONNECTED_ELSEWHERE";
  if (status === 422) return "VALIDATION_ERROR";
  return "UNAVAILABLE";
}

/** Who answers for the keys: Telegram for a bot token, Meta for WhatsApp and Instagram. */
export function serviceOf(channel: MessengerChannel): string {
  return channel === "TELEGRAM" ? "Telegram" : "Meta";
}
