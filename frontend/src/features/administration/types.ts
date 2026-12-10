import type { ChannelsDto } from "@/services/api/reads";

/**
 * The Channels page: Telegram, WhatsApp and Instagram as the backend reports them. "owner-only" when
 * the account may not even see the list, "unavailable" when it could not be read.
 */
export type IntegrationsScreenModel =
  | { readonly state: "ready"; readonly channels: ChannelsDto; readonly canManage: boolean }
  | { readonly state: "owner-only" | "unavailable" };

/** The time zone the workspace shows dates in (see i18n/request.ts); the screen words it. */
export type WorkspaceTimeZone = "almaty";

export interface SettingsScreenModel {
  readonly timeZone: WorkspaceTimeZone;
}

/**
 * Activity log and AI activity have no backend yet. The screens say so in one line and show no
 * records, sample or otherwise.
 */
export interface ComingSoonScreenModel {
  readonly state: "coming-soon";
}
export type AuditScreenModel = ComingSoonScreenModel;
export type AgentRunsScreenModel = ComingSoonScreenModel;
