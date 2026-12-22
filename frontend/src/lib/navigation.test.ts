import { describe, expect, it } from "vitest";
import {
  authenticationRoute,
  customerRoute,
  findNavigationLabel,
  findNavigationTrail,
  flatNavigation,
  isRouteActive,
  mobileTabs,
  sidebarGroups,
  staffNavigation,
} from "./navigation";
import { matchNavigation } from "@/components/layout/NavigationSearch";
import { shell } from "@/i18n/messages/shell";
import { findNavigationTrailKeys } from "./navigation";

describe("staff navigation", () => {
  it("keeps an owner's order: home, conversations, shop, assistant, reports, settings", () => {
    expect(staffNavigation.map((area) => area.label)).toEqual(["Home", "Conversations", "Shop", "Assistant", "Reports", "Settings"]);
  });

  it("keeps every approved route under a plain-language label", () => {
    expect(staffNavigation.map((area) => [area.label, area.children?.map((item) => [item.label, item.href]) ?? []])).toEqual([
      ["Home", []],
      ["Conversations", [["Inbox", "/conversations"], ["Needs review", "/escalations"]]],
      ["Shop", [["Products and stock", "/products"], ["Orders", "/orders"], ["Customers", "/customers"]]],
      ["Assistant", [["What it knows", "/documents"], ["Channels", "/integrations"]]],
      ["Reports", []],
      ["Settings", []],
    ]);
  });

  it("leaves screens that are not ready for owners out of the menu", () => {
    const routes = staffNavigation.flatMap((area) => [area.href, ...(area.children?.map((item) => item.href) ?? [])]);
    expect(routes).not.toContain("/audit");
    expect(routes).not.toContain("/agent-runs");
  });

  it("keeps sign-in and customer chat outside staff navigation", () => {
    const staffRoutes = staffNavigation.flatMap((area) => [area.href, ...(area.children?.map((item) => item.href) ?? [])]);
    expect(staffRoutes).not.toContain(authenticationRoute.href);
    expect(staffRoutes).not.toContain(customerRoute.href);
  });

  it("uses no internal jargon in any label", () => {
    for (const item of flatNavigation()) expect(item.label).not.toMatch(/agent run|audit|integration|escalation|analytics/i);
  });
});

describe("route matching", () => {
  it("matches detail routes without matching unrelated prefixes", () => {
    expect(isRouteActive("/orders/order-1", "/orders")).toBe(true);
    expect(isRouteActive("/orders-archive", "/orders")).toBe(false);
    expect(isRouteActive("/overview/extra", "/overview")).toBe(false);
  });

  it("returns the most specific label", () => {
    expect(findNavigationLabel("/analytics")).toBe("Reports");
    expect(findNavigationLabel("/orders/order-1")).toBe("Orders");
    expect(findNavigationLabel("/conversations")).toBe("Inbox");
  });
});

describe("shell navigation", () => {
  it("gives every staff destination an icon for the tablet icon rail", () => {
    const items = staffNavigation.flatMap((area) => [area, ...(area.children ?? [])]);
    expect(items.every((item) => Boolean(item.icon))).toBe(true);
  });

  it("uses the four most-used screens as mobile tabs", () => {
    expect(mobileTabs.map((tab) => [tab.label, tab.href])).toEqual([
      ["Home", "/overview"],
      ["Inbox", "/conversations"],
      ["Orders", "/orders"],
      ["Reports", "/analytics"],
    ]);
  });

  it("lists every screen once for search and the More sheet", () => {
    const hrefs = flatNavigation().map((item) => item.href);
    expect(new Set(hrefs).size).toBe(hrefs.length);
    expect(flatNavigation().map((item) => item.label)).toContain("Customers");
    expect(flatNavigation().map((item) => item.label)).not.toContain("Shop");
  });

  it("puts every screen in one sidebar group: daily work, then setup", () => {
    const [daily, setup] = sidebarGroups().map((group) => group.map((item) => item.label));
    expect(daily).toEqual(["Home", "Inbox", "Needs review", "Products and stock", "Orders", "Customers", "Reports"]);
    expect(setup).toEqual(["What it knows", "Channels", "Settings"]);
    expect([...daily, ...setup].sort()).toEqual(flatNavigation().map((item) => item.label).sort());
  });

  it("matches header search by exact label, then prefix, then substring", () => {
    expect(matchNavigation("orders")?.href).toBe("/orders");
    expect(matchNavigation("needs")?.href).toBe("/escalations");
    expect(matchNavigation("what it")?.href).toBe("/documents");
    expect(matchNavigation("   ")).toBeUndefined();
    expect(matchNavigation("payroll")).toBeUndefined();
  });
});

describe("header trail", () => {
  it("names the group and the screen", () => {
    expect(findNavigationTrail("/orders/ORD-1042")).toEqual(["Shop", "Orders"]);
    expect(findNavigationTrail("/escalations")).toEqual(["Conversations", "Needs review"]);
    expect(findNavigationTrail("/conversations")).toEqual(["Conversations", "Inbox"]);
    expect(findNavigationTrail("/analytics")).toEqual(["Reports"]);
    expect(findNavigationTrail("/documents")).toEqual(["Assistant", "What it knows"]);
  });
});

describe("translated navigation", () => {
  it("keeps every English label identical to its message, so search and translations agree", () => {
    for (const item of [...staffNavigation, ...flatNavigation(), ...mobileTabs]) expect(shell.en.nav[item.key]).toBe(item.label);
  });

  it("gives the header trail as translation keys", () => {
    expect(findNavigationTrailKeys("/orders/ORD-1042")).toEqual(["business", "orders"]);
    expect(findNavigationTrailKeys("/unknown")).toEqual(["workspace"]);
  });

  it("matches header search against translated labels", () => {
    const russian = (item: { readonly key: keyof typeof shell.ru.nav }) => shell.ru.nav[item.key];
    expect(matchNavigation("заказ", flatNavigation(), russian)?.href).toBe("/orders");
    expect(matchNavigation("склад", flatNavigation(), russian)?.href).toBe("/products");
  });
});

