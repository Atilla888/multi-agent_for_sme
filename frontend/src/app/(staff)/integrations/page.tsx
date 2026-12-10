import { getIntegrationsScreen, IntegrationsScreen } from "@/features/administration";

export default function IntegrationsPage() {
  return <IntegrationsScreen model={getIntegrationsScreen()} />;
}
