/**
 * Where a customer wrote from: WhatsApp, Instagram, Telegram or the website chat.
 * A small tinted mark plus the channel name, so channels are told apart at a glance;
 * the name is always written out, so colour never carries the meaning alone.
 */
export type ChannelKey = "WHATSAPP" | "INSTAGRAM" | "TELEGRAM" | "WEB";

export const channelNames: Readonly<Record<ChannelKey, string>> = {
  WHATSAPP: "WhatsApp",
  INSTAGRAM: "Instagram",
  TELEGRAM: "Telegram",
  WEB: "Web Chat",
};

/** Maps a display name ("Web Chat", "whatsapp"…) or API value to a channel key. */
export function channelKey(value: string | null | undefined): ChannelKey | null {
  const normalised = (value ?? "").toUpperCase().replace(/[^A-Z]/g, "");
  if (normalised === "WEBCHAT" || normalised === "WEB") return "WEB";
  return normalised === "WHATSAPP" || normalised === "INSTAGRAM" || normalised === "TELEGRAM" ? normalised : null;
}

const glyphs: Readonly<Record<ChannelKey, string>> = {
  // Speech bubble with a handset.
  WHATSAPP: "M12 3.5a8.5 8.5 0 0 0-7.3 12.8L3.5 20.5l4.3-1.1A8.5 8.5 0 1 0 12 3.5Zm-2.6 4.6c.3 0 .5 0 .7.5l.7 1.6c.1.2 0 .4-.1.6l-.5.6c-.1.1-.2.3 0 .5a6 6 0 0 0 2.9 2.6c.2.1.4.1.5 0l.7-.8c.2-.2.4-.2.6-.1l1.6.8c.2.1.4.2.4.4 0 .6-.3 1.3-.9 1.6-.6.3-1.4.4-2.4 0a9 9 0 0 1-4.6-4.3c-.5-1-.4-1.9 0-2.6.3-.4.6-.6 1-.6Z",
  // Rounded square camera.
  INSTAGRAM: "M7.5 3.5h9a4 4 0 0 1 4 4v9a4 4 0 0 1-4 4h-9a4 4 0 0 1-4-4v-9a4 4 0 0 1 4-4Zm4.5 5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Zm5-1.6h.01",
  // Paper plane.
  TELEGRAM: "M20.5 4.5 3.5 11.2l5 1.8 1.9 5.8 2.8-3.3 4.6 3.4 2.7-14.4ZM8.5 13l9-6.3-6.8 7.6",
  // Globe.
  WEB: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-9-9h18M12 3c2.4 2.6 3.6 5.6 3.6 9s-1.2 6.4-3.6 9c-2.4-2.6-3.6-5.6-3.6-9S9.6 5.6 12 3Z",
};

export function ChannelIcon({ channel, size = 16, className = "" }: { readonly channel: ChannelKey; readonly size?: number; readonly className?: string }) {
  return (
    <span className={`channel-icon channel-icon--${channel.toLowerCase()} ${className}`.trim()} style={{ width: size + 6, height: size + 6 }} aria-hidden="true">
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" focusable="false">
        <path d={glyphs[channel]} />
      </svg>
    </span>
  );
}

/** Channel mark plus its name; falls back to the given text for an unknown channel. */
export function ChannelBadge({ channel, fallback, className = "" }: { readonly channel: string | null | undefined; readonly fallback?: string; readonly className?: string }) {
  const key = channelKey(channel);
  return (
    <span className={`channel-badge ${className}`.trim()}>
      {key ? <ChannelIcon channel={key} size={12} /> : null}
      <span>{key ? channelNames[key] : (fallback ?? channel ?? "")}</span>
    </span>
  );
}
