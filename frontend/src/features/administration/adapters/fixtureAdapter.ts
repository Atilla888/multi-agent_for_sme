import { previewChannels } from "../fixtures/demoAdministration";
import type { AgentRunsScreenModel, AuditScreenModel, IntegrationsScreenModel, SettingsScreenModel } from "../types";

type Query = Record<string, string | string[] | undefined>;

/**
 * Screen models for the design preview (no backend): Channels with nothing connected, Settings,
 * Activity log and AI activity. The live Channels page reads the backend instead (app/(staff)/integrations).
 * The query is accepted for compatibility and ignored.
 */
export const getIntegrationsScreen: (query?: Query) => IntegrationsScreenModel = () => ({ state: "ready", channels: previewChannels, canManage: true });
export const getSettingsScreen: (query?: Query) => SettingsScreenModel = () => ({ timeZone: "almaty" });
export const getAuditScreen: (query?: Query) => AuditScreenModel = () => ({ state: "coming-soon" });
export const getAgentRunsScreen: (query?: Query) => AgentRunsScreenModel = () => ({ state: "coming-soon" });

/** Older names, kept for the design-preview script. */
export const getIntegrationsFixtureScreen = getIntegrationsScreen;
export const getSettingsFixtureScreen = getSettingsScreen;
export const getAuditFixtureScreen = getAuditScreen;
export const getAgentRunsFixtureScreen = getAgentRunsScreen;
