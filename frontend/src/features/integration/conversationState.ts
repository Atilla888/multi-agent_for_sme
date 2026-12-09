import type { ConversationSummaryDto } from "@/services/api/reads";
import type { ProductState } from "@/types/states";

/** Plain-language state for a conversation, derived from its status and the latest agent run. */
export function conversationState(
  item: Pick<ConversationSummaryDto, "status" | "run_status" | "outcome">,
): ProductState {
  if (item.outcome === "OUTCOME_UNKNOWN") return "outcome-unknown";
  if (item.status === "ESCALATED" || item.run_status === "WAITING_HUMAN") return "waiting-human";
  if (item.run_status === "FAILED") return "known-failure";
  if (item.run_status === "RUNNING") return "processing";
  if (item.status === "CLOSED") return "confirmed";
  return "success";
}
