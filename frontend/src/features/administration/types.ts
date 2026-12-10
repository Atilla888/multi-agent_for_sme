import type { ChannelKey } from "@/components/ui/ChannelIcon";

/**
 * How a channel can be switched on today. There is no connection API yet, so the screen never
 * claims a channel is connected or checked: "on-request" means the platform team connects it,
 * "coming-soon" means it cannot be connected yet.
 */
export type ChannelAvailability = "on-request" | "coming-soon";

export interface ChannelCardView {
  readonly id: string;
  readonly channel: ChannelKey;
  readonly availability: ChannelAvailability;
  /** Kept null: the screen has no live connection state to show. */
  readonly mode: null;
}

export interface IntegrationsScreenModel {
  readonly items: readonly ChannelCardView[];
}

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
