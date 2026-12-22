import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AuthenticatedSession } from "@/types/auth";
import { withLocale } from "@/test/intl";

vi.mock("next/navigation", () => ({
  usePathname: () => "/orders",
  useRouter: () => ({ push() {}, replace() {}, prefetch() {} }),
}));

import { AppShell } from "@/components/layout/AppShell";
import { flatNavigation } from "@/lib/navigation";
import { assistantTargets, parseAssistantAnswer, type AssistantAnswerDto } from "@/services/api/reads";
import { AssistantPanel } from "./AssistantPanel";
import { StaticAssistant } from "./AssistantProvider";
import { ask, keepNumbersWhole, linkHref, screenOf, type Turn } from "./model";

const id = "c05c5959-95c4-54b5-9fe4-47ae815f67c9";
const thread = "e2133f11-27e0-51b9-9025-b72e1742633a";
const answer: AssistantAnswerDto = {
  answer: "Не хватает 1 пары.\n- Напишите клиенту", thread_id: thread,
  links: [{ target: "order", id, label: "ALA-319940" }, { target: "products_out", id: null, label: null }],
};
const session = (role: "OWNER" | "OPERATOR"): AuthenticatedSession => ({ subject: "s-1", displayName: "Aruzhan Kassym", roles: [role], activeBusinessId: "b-1", expiresAt: "", businessName: "North Shop" });
const panel = (state: { path?: string; turns?: readonly Turn[]; busy?: boolean }) =>
  withLocale("ru", () => renderToStaticMarkup(<StaticAssistant state={{ path: "/orders", ...state }}><AssistantPanel /></StaticAssistant>));

afterEach(() => vi.unstubAllGlobals());

describe("the owner's chat", () => {
  it("can be opened from the shell of every screen, by the owner only", () => {
    const owner = renderToStaticMarkup(<AppShell session={session("OWNER")}>x</AppShell>);
    expect(owner).toContain('id="assistant-launcher"');
    expect(owner).toContain('aria-expanded="false"');
    expect(owner).not.toContain('id="assistant-panel"');
    expect(renderToStaticMarkup(<AppShell session={session("OPERATOR")}>x</AppShell>)).not.toContain("assistant-launcher");
  });

  it("knows every screen of the menu and the open records", () => {
    for (const item of flatNavigation()) expect(screenOf(item.href), item.href).not.toBe("other");
    expect(["/orders?status=NEEDS_ATTENTION", `/orders/${id}`, `/customers/${id}`, `/conversations/${id}`, "/escalations", "/nowhere", "/"].map(screenOf))
      .toEqual(["orders", "order", "customer", "conversation", "needs_attention", "other", "other"]);
  });

  it("names the screen and offers questions that suit it", () => {
    const order = panel({ path: `/orders/${id}` });
    expect(order).toContain("Смотрит на: открытый заказ");
    expect(order).toContain("Что не так с этим заказом?");
    expect(panel({ path: "/products" })).toContain("Каких популярных товаров нет на складе?");
    expect(withLocale("kk", () => renderToStaticMarkup(<StaticAssistant state={{ path: "/analytics" }}><AssistantPanel /></StaticAssistant>))).toContain("Есептер");
  });

  it("shows the answer with its links", () => {
    const markup = panel({ turns: [{ id: 0, question: "Что не так?", path: "/orders", answer }] });
    expect(markup).toContain("Не хватает 1 пары.");
    expect(markup).toContain(`href="/orders/${id}"`);
    expect(markup).toContain("Открыть заказ ALA-319940");
    expect(markup).toContain('href="/products?status=out"');
    expect(markup).not.toContain("assistant-panel__examples");
  });

  it("keeps the thread on another screen, says where each question was asked and offers new ones", () => {
    const markup = panel({ path: "/products", turns: [{ id: 0, question: "Раз", path: "/orders", answer }, { id: 1, question: "Два", path: "/analytics", answer }] });
    expect(markup).toContain("Раз");
    expect(markup).toContain("Вопрос с экрана: Отчёты");
    expect(markup).toContain("Что пора дозаказать?");
  });

  it("escapes markup in an answer", () => {
    const markup = panel({ turns: [{ id: 0, question: "?", path: "/orders", answer: { ...answer, answer: "<img src=x onerror=alert(1)>" } }] });
    expect(markup).not.toContain("<img");
  });

  it("words each failure and offers what helps", () => {
    const failed = (failure: Turn["failure"]) => panel({ turns: [{ id: 0, question: "?", path: "/orders", failure }] });
    expect(failed("forbidden")).toContain("Спрашивать может только владелец");
    expect(failed("forbidden")).not.toContain("Повторить");
    expect(failed("signedOut")).toContain('href="/login"');
    expect(failed("unavailable")).toContain("Повторить");
    expect(panel({ busy: true, turns: [{ id: 0, question: "?", path: "/orders" }] })).toContain("Смотрю данные…");
  });

  it("keeps an amount on one line", () => {
    expect(keepNumbersWhole("Выручка 141 332 350 ₸, 7 дней, 16.4 %")).toBe("Выручка 141\u202f332\u202f350\u00a0₸, 7 дней, 16.4\u00a0%");
  });

  it("has an address for every place the server may point to", () => {
    for (const target of assistantTargets) expect(linkHref({ target, id: null, label: null })).toMatch(/^\/[a-z]+/);
  });
});

describe("asking", () => {
  const question = { question: "Что не так?", path: `/orders/${id}`, locale: "ru", threadId: null };

  it("sends the question, the address and the language, never figures", async () => {
    const fetched = vi.fn(async () => Response.json(answer));
    vi.stubGlobal("fetch", fetched);
    expect(await ask(question)).toEqual(answer);
    expect(await ask({ ...question, threadId: thread })).toEqual(answer);
    const bodies = (fetched.mock.calls as unknown as [string, RequestInit][]).map(([, init]) => JSON.parse(String(init.body)));
    expect(bodies[0]).toEqual({ question: "Что не так?", path: `/orders/${id}`, locale: "ru" });
    expect(bodies[1].thread_id).toBe(thread);
  });

  it("tells a refusal, an ended session and an outage apart", async () => {
    for (const [status, expected] of [[403, "forbidden"], [401, "signedOut"], [503, "unavailable"], [422, "unavailable"]] as const) {
      vi.stubGlobal("fetch", async () => Response.json({}, { status }));
      expect(await ask(question)).toBe(expected);
    }
    vi.stubGlobal("fetch", async () => { throw new TypeError("offline"); });
    expect(await ask(question)).toBe("unavailable");
  });

  it("accepts only a well-formed answer from the backend", () => {
    expect(parseAssistantAnswer({ ...answer, screen: "orders", tools: [], data_through: null, latency_ms: 5 })).toEqual(answer);
    for (const broken of [{ target: "https://evil.example", id: null, label: null }, { target: "order", id: "../x", label: null }]) {
      expect(() => parseAssistantAnswer({ ...answer, links: [broken] })).toThrow();
    }
  });
});
