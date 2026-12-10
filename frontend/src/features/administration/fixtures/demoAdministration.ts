import type { ChannelCardView } from "../types";

/**
 * The four channels, in the order shop owners ask about them. Telegram is connected by the platform
 * team on request (a bot token); the others are not available yet. Nothing here claims a live connection.
 */
export const channelCards: readonly ChannelCardView[] = [
  { id: "channel-telegram", channel: "TELEGRAM", availability: "on-request", mode: null },
  { id: "channel-whatsapp", channel: "WHATSAPP", availability: "coming-soon", mode: null },
  { id: "channel-instagram", channel: "INSTAGRAM", availability: "coming-soon", mode: null },
  { id: "channel-web", channel: "WEB", availability: "coming-soon", mode: null },
];

/** The same cards with the older readiness word, still read by the shared state-wording test. Never "UNAVAILABLE". */
export const demoIntegrations: readonly (ChannelCardView & { readonly readiness: string })[] = channelCards.map((card) => ({ ...card, readiness: card.availability === "on-request" ? "ON_REQUEST" : "COMING_SOON" }));
