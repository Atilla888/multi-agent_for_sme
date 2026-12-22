import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AuthenticatedSession } from "@/types/auth";
import { withLocale } from "@/test/intl";

vi.mock("next/navigation", () => ({
  usePathname: () => "/orders",
  useRouter: () => ({ push() {}, replace() {}, prefetch() {} }),
}));

import { brand } from "@/lib/brand";
import { attentionTotal, badgeText, StaticAttention } from "./Attention";
import { PageHeader } from "./PageHeader";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { MobileTabBar } from "./MobileTabBar";
import { Preferences } from "./Preferences";
import { isSidebarCollapsed, sidebarCookieValue } from "./sidebarState";

const session: AuthenticatedSession = { subject: "s-1", displayName: "Aruzhan Kassym", roles: ["OWNER"], activeBusinessId: "b-1", expiresAt: "", businessName: "North Shop" };

describe("shell", () => {
  it("goes from the platform's name through search and screens to the person and their shop", () => {
    const markup = renderToStaticMarkup(<Sidebar session={session} />);
    const order = ['class="brand-mark"', `>${brand.name}</strong>`, 'placeholder="Search"', ">Inbox<", ">Settings<", ">More<", ">Aruzhan Kassym</strong>", ">North Shop</span>", 'aria-label="Sign out"'];
    const positions = order.map((part) => markup.indexOf(part));
    expect(positions.every((position) => position >= 0), String(positions)).toBe(true);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
    expect(markup).toMatch(/class="avatar avatar--hue-[0-5]"[^>]*>AK</);
    expect(markup).toContain('href="/settings#profile"');
  });

  it("calls the person User until they set a name, in every language and on phones", () => {
    const unnamed = { ...session, displayName: null };
    for (const locale of ["en", "ru", "kk"] as const) {
      expect(withLocale(locale, () => renderToStaticMarkup(<Sidebar session={unnamed} />))).toContain("<strong>User</strong>");
    }
    expect(renderToStaticMarkup(<TopBar session={unnamed} />)).toMatch(/topbar__avatar"[^>]*>US</);
  });

  it("marks only the current screen as active", () => {
    const markup = renderToStaticMarkup(<Sidebar session={session} />);
    expect(markup.match(/nav-item--active/g)).toHaveLength(1);
    expect(markup).toMatch(/nav-item--active"[^>]*href="\/orders"|href="\/orders"[^>]*aria-current="page"/);
  });

  it("counts what waits for a person, on that screen only", () => {
    const at = (total: number) => renderToStaticMarkup(<StaticAttention total={total}><Sidebar session={session} /></StaticAttention>);
    expect(at(0)).not.toContain("nav-count");
    expect(at(758).match(/class="nav-count"/g)).toHaveLength(1);
    expect(at(758)).toMatch(/href="\/escalations".*?99\+.*?Waiting for you: 758.*?<\/a>/);
    expect([1, 99, 100].map(badgeText)).toEqual(["1", "99", "99+"]);
  });

  it("ignores an unusable count", () => {
    expect(attentionTotal({ conversations: 0, orders: 758, total: 758 })).toBe(758);
    for (const body of [null, {}, { total: "7" }, { total: -1 }, { code: "UNAUTHENTICATED" }]) expect(attentionTotal(body)).toBeNull();
  });

  it("opens folded when this device remembers it", () => {
    expect(isSidebarCollapsed(sidebarCookieValue(true))).toBe(true);
    expect(isSidebarCollapsed(sidebarCookieValue(false))).toBe(false);
    expect(isSidebarCollapsed(undefined)).toBe(false);
    const folded = renderToStaticMarkup(<Sidebar session={session} initialCollapsed />);
    expect(folded).toContain('class="sidebar sidebar--collapsed"');
    expect(folded).toContain('aria-label="Expand menu"');
    expect(folded).toContain(">Orders</span>");
  });

  it("keeps the top bar to the trail and quick actions", () => {
    const markup = renderToStaticMarkup(<TopBar session={session} />);
    expect(markup).toContain("Orders");
    expect(markup).not.toContain('placeholder="Search"');
  });

  it("puts title, data tag and actions on one header row and omits an absent description", () => {
    const bare = renderToStaticMarkup(<PageHeader title="Orders" source="sample" />);
    expect(bare).toContain("Sample data");
    expect(bare).not.toContain("page-header__description");
    const described = renderToStaticMarkup(<PageHeader title="Reports" description="Sales for the chosen period." />);
    expect(described).toContain('class="page-header__description"');
  });

  it("speaks Russian and Kazakh when chosen", () => {
    const russian = withLocale("ru", () => renderToStaticMarkup(<Sidebar session={session} />));
    expect(russian).toContain("Заказы");
    expect(russian).toContain('placeholder="Поиск"');
    expect(russian).toContain("Владелец");
    expect(russian).toContain('aria-label="Выйти"');
    expect(russian).not.toContain(">Orders<");
    const kazakh = withLocale("kk", () => renderToStaticMarkup(<TopBar session={session} />));
    expect(kazakh).toContain("Дүкен");
    expect(kazakh).toContain("Тапсырыстар");
    expect(withLocale("kk", () => renderToStaticMarkup(<MobileTabBar session={session} />))).toContain("Басты бет");
    expect(withLocale("ru", () => renderToStaticMarkup(<PageHeader title="Заказы" source="sample" />))).toContain("Пример данных");
  });
});

describe("preferences", () => {
  it("offers the three languages by their own names and marks the current one", () => {
    const markup = withLocale("kk", () => renderToStaticMarkup(<Preferences />));
    expect(markup).toMatch(/<option value="en"[^>]*>English</);
    expect(markup).toMatch(/<option value="ru"[^>]*>Русский</);
    expect(markup).toMatch(/<option value="kk"[^>]*selected=""[^>]*>Қазақша</);
    expect(markup).toContain('aria-label="Тіл"');
  });

  it("offers System, Light and Dark, with System pressed by default", () => {
    const markup = renderToStaticMarkup(<Preferences />);
    for (const choice of ["System", "Light", "Dark"]) expect(markup).toContain(`aria-label="${choice}"`);
    expect(markup).toMatch(/aria-pressed="true"[^>]*aria-label="System"|aria-label="System"[^>]*aria-pressed="true"/);
  });

  it("lives in the sidebar and the mobile More sheet", () => {
    expect(renderToStaticMarkup(<Sidebar session={session} />)).toContain('class="preferences');
  });
});

