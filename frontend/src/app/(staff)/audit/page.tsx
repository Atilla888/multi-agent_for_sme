import { AuditScreen, getAuditScreen } from "@/features/administration";

export default function AuditPage() {
  return <AuditScreen model={getAuditScreen()} />;
}
