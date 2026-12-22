import type { BusinessProfileDto } from "@/services/api/reads";

export const profileMessages = ["saved", "stale", "invalid", "forbidden", "failed", "preview"] as const;
export type ProfileMessage = (typeof profileMessages)[number];

export interface BusinessProfileModel {
  /** Null when the profile could not be read (demo mode or a failed read). */
  readonly profile: BusinessProfileDto | null;
  readonly canEdit: boolean;
  readonly message: ProfileMessage | null;
}

export const profileNameMax = 80;

export interface ProfileNameModel {
  /** The saved name; null until the person sets one. */
  readonly name: string | null;
  readonly canEdit: boolean;
  readonly message: ProfileMessage | null;
}

/** Collapses spaces like the backend does; null when the name is empty or longer than `max` characters. */
function validName(raw: string, max: number): string | null {
  const name = raw.split(/\s+/).filter(Boolean).join(" ");
  const length = [...name].length;
  return length >= 1 && length <= max ? name : null;
}

export function validBusinessName(raw: string): string | null {
  return validName(raw, 120);
}

export function validProfileName(raw: string): string | null {
  return validName(raw, profileNameMax);
}

/** Which message to show after a failed save. */
export function profileOutcome(status: number): ProfileMessage {
  if (status === 409) return "stale";
  if (status === 422) return "invalid";
  if (status === 403) return "forbidden";
  return "failed";
}

export function profileMessage(value: string | string[] | undefined): ProfileMessage | null {
  const raw = Array.isArray(value) ? value[0] : value;
  return profileMessages.find((message) => message === raw) ?? null;
}
