import type { ReactNode } from "react";
import { AttentionProvider } from "./Attention";
import { MainContent } from "./MainContent";
import { MobileTabBar } from "./MobileTabBar";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import type { AuthenticatedSession } from "@/types/auth";

export function AppShell({ children, session, sidebarCollapsed }: { readonly children: ReactNode; readonly session?: AuthenticatedSession; readonly sidebarCollapsed?: boolean }) {
  return (
    <AttentionProvider refreshKey={session}>
      <div className="app-shell">
        <Sidebar session={session} initialCollapsed={sidebarCollapsed} />
        <div className="app-shell__workspace">
          <TopBar session={session} />
          <MainContent>{children}</MainContent>
        </div>
        <MobileTabBar session={session} />
      </div>
    </AttentionProvider>
  );
}
