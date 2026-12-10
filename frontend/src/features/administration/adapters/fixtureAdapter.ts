import { channelCards } from "../fixtures/demoAdministration";
import type { AgentRunsScreenModel, AuditScreenModel, IntegrationsScreenModel, SettingsScreenModel } from "../types";

type Query = Record<string, string | string[] | undefined>;

/**
 * Screen models for Channels, Settings, Activity log and AI activity. None of them read the backend:
 * there is no API for channel connections, the audit log or agent runs yet, so the models only say
 * what is true without one. The query is accepted for compatibility and ignored.
 */
export const getIntegrationsScreen: (query?: Query) => IntegrationsScreenModel = () => ({ items: channelCards });
export const getSettingsScreen: (query?: Query) => SettingsScreenModel = () => ({ timeZone: "almaty" });
export const getAuditScreen: (query?: Query) => AuditScreenModel = () => ({ state: "coming-soon" });
export const getAgentRunsScreen: (query?: Query) => AgentRunsScreenModel = () => ({ state: "coming-soon" });

/** Older names, kept for the design-preview script. */
export const getIntegrationsFixtureScreen = getIntegrationsScreen;
export const getSettingsFixtureScreen = getSettingsScreen;
export const getAuditFixtureScreen = getAuditScreen;
export const getAgentRunsFixtureScreen = getAgentRunsScreen;
