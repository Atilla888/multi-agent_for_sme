import { AgentRunsScreen, getAgentRunsScreen } from "@/features/administration";

export default function AgentRunsPage() {
  return <AgentRunsScreen model={getAgentRunsScreen()} />;
}
