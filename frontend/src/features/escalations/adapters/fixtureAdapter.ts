import { demoEscalationItems, demoEscalationOrders } from "../fixtures/demoEscalations";
import type { EscalationsScreenModel } from "../types";

/** Sample list for local preview mode. Pass "empty" to see the screen with nothing waiting. */
export function getEscalationsFixtureScreen(scenario = "waiting-human"): EscalationsScreenModel {
  const empty = scenario === "empty";
  return { mode: "sample", state: "ready", items: empty ? [] : demoEscalationItems, orders: empty ? [] : demoEscalationOrders, orderCount: empty ? 0 : demoEscalationOrders.length, now: "2026-10-14T12:00:00+05:00" };
}
