import type { ConversationActor } from "./types";

/** True for the AI specialists (Consultant, Support, Analytics), which are shown with a neutral agent avatar. */
export function isAgent(name: string): boolean {
  return /^(Consultant|Support|Analytics)\b/.test(name);
}

/** Where each actor's name lives under conversations.actors. */
export const actorKey = {
  Customer: "customer",
  "Human Operator": "humanOperator",
  "Consultant Agent": "consultantAgent",
  "Support Agent": "supportAgent",
  "Analytics Agent": "analyticsAgent",
  System: "system",
} as const satisfies Record<ConversationActor, string>;
