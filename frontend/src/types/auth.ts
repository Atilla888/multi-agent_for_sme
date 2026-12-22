export type StaffRole = "OWNER" | "OPERATOR" | "PLATFORM_ADMIN";

export interface AuthenticatedSession {
  readonly subject: string;
  /** The name this person chose in Settings; null until they set one. */
  readonly displayName: string | null;
  readonly roles: readonly StaffRole[];
  readonly activeBusinessId: string | null;
  readonly expiresAt: string;
  readonly businessName?: string | null;
}
