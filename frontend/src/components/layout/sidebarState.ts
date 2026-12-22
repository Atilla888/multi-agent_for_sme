/** Cookie that remembers on this device whether the sidebar is folded, so the server draws it right at once. */
export const sidebarCookie = "sidebar";

export function sidebarCookieValue(collapsed: boolean): string {
  return collapsed ? "collapsed" : "open";
}

export function isSidebarCollapsed(saved: string | undefined): boolean {
  return saved === "collapsed";
}
