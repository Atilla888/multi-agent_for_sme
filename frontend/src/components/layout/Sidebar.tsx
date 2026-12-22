"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { BrandMark } from "@/components/ui/BrandMark";
import { Icon } from "@/components/ui/Icon";
import { brand } from "@/lib/brand";
import { sidebarGroups } from "@/lib/navigation";
import type { AuthenticatedSession } from "@/types/auth";
import { NavigationSearch } from "./NavigationSearch";
import { savePreference } from "./Preferences";
import { ProfileLink } from "./ProfileLink";
import { SidebarLink } from "./SidebarLink";
import { SidebarMore } from "./SidebarMore";
import { sidebarCookie, sidebarCookieValue } from "./sidebarState";

/**
 * Staff sidebar: the platform's name, search, daily screens, then setup screens, “More” and the
 * signed-in person at the bottom. It can be folded to an icon rail; tablets always show the rail.
 */
export function Sidebar({ session, initialCollapsed = false }: { readonly session?: AuthenticatedSession; readonly initialCollapsed?: boolean }) {
  const t = useTranslations("shell");
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const toggleLabel = t(collapsed ? "expandMenu" : "collapseMenu");

  function toggle() {
    savePreference(sidebarCookie, sidebarCookieValue(!collapsed));
    setCollapsed(!collapsed);
  }

  return (
    <aside className={`sidebar ${collapsed ? "sidebar--collapsed" : ""}`.trim()}>
      <div className="sidebar__inner">
        <div className="sidebar__brand">
          <Link className="sidebar__brand-link" href="/overview" title={brand.name}>
            <BrandMark />
            <strong className="sidebar__brand-text">{brand.name}</strong>
          </Link>
          <button className="sidebar__icon-button sidebar__toggle" type="button" aria-label={toggleLabel} aria-expanded={!collapsed} title={toggleLabel} onClick={toggle}>
            <Icon name="panel" size={17} />
          </button>
        </div>

        <NavigationSearch />

        <nav className="sidebar__nav" aria-label={t("mainNav")}>
          {sidebarGroups().map((group) => (
            <ul className="nav-list" key={group[0].href}>
              {group.map((item) => <li key={item.href}><SidebarLink item={item} pathname={pathname} /></li>)}
            </ul>
          ))}
        </nav>

        <SidebarMore />

        <div className="sidebar__profile">
          <ProfileLink session={session} />
          {session ? (
            <form action="/api/auth/logout" method="post">
              <button className="sidebar__icon-button" type="submit" aria-label={t("account.signOut")} title={t("account.signOut")}>
                <Icon name="logout" size={16} />
              </button>
            </form>
          ) : null}
        </div>
      </div>
    </aside>
  );
}
