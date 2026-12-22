import type { AuthenticatedSession } from "@/types/auth";

/** Shown until the person sets their own name in Settings; the same word in every language. */
export const defaultProfileName = "User";

/** The signed-in person's name for the sidebar, the phone menu and avatars. */
export function profileName(session: AuthenticatedSession): string {
  return session.displayName ?? defaultProfileName;
}

/** The shop's name (or a short ID while the backend has no name), or the given fallback when there is no active business. */
export function businessLabel(session: AuthenticatedSession | undefined, fallback: string): string {
  if (session?.businessName) return session.businessName;
  const id = session?.activeBusinessId;
  return id ? (id.length > 12 ? `${id.slice(0, 8)}…` : id) : fallback;
}

/** Two-letter initials for the avatar, e.g. "Aruzhan Kassym" → "AK". */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

/** Header date line, e.g. "Tuesday, 15 October". Uses the business time zone so server and browser agree. */
export function headerDate(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Almaty" }).formatToParts(now);
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value ?? "";
  return `${part("weekday")}, ${part("day")} ${part("month")}`;
}
