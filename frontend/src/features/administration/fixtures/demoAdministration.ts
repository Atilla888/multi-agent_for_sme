import type { ChannelsDto } from "@/services/api/reads";

/** Design preview (no backend): the three messengers, none connected yet. Claims no connection. */
export const previewChannels: ChannelsDto = {
  public_url_ready: true,
  items: (["TELEGRAM", "WHATSAPP", "INSTAGRAM"] as const).map((channel) => ({ channel, connected: false, account: null, connected_at: null, last_message_at: null, setup: null })),
};
