import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { withLocale } from "@/test/intl";
import { getIntegrationsScreen } from "./adapters/fixtureAdapter";
import { IntegrationsScreen } from "./components/IntegrationsScreen";

function render(locale: "en" | "ru" | "kk" = "en") { return withLocale(locale, () => renderToStaticMarkup(<IntegrationsScreen model={getIntegrationsScreen()} />)); }

describe("Channels", () => {
  it("shows Telegram, WhatsApp, Instagram and the website chat, and claims no connection", () => {
    expect(getIntegrationsScreen().items.map((item) => item.channel)).toEqual(["TELEGRAM", "WHATSAPP", "INSTAGRAM", "WEB"]);
    expect(getIntegrationsScreen().items.every((item) => item.mode === null)).toBe(true);
    const markup = render();
    for (const channel of ["Telegram", "WhatsApp", "Instagram", "Website chat"]) expect(markup).toContain(channel);
    expect(markup).not.toMatch(/Web Chat|Connected<|Not set up|Not connected|Unavailable|Last checked|Sample data/);
  });

  it("has no disabled buttons and is network-free", () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const markup = render();
    expect(fetchSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
    expect(markup).not.toMatch(/<button|disabled/);
  });

  it("says in Russian how Telegram is connected and that the rest are coming", () => {
    const ru = render("ru");
    expect(ru).toContain("<h1>Каналы</h1>");
    expect(ru).toContain("Каналы — это мессенджеры, где ассистент отвечает вашим покупателям.");
    expect(ru).toContain("Чат на сайте");
    expect(ru).toContain("напишите в поддержку платформы");
    expect(ru.match(/>Скоро</g)?.length).toBe(3);
    for (const stale of ["Web Chat", "Подключить", "Проверить подключение", "Недоступно", "Не настроено", "Последняя проверка", "Не проводилась", "Пример данных"]) expect(ru).not.toContain(stale);
  });

  it("speaks Kazakh", () => {
    const kk = render("kk");
    expect(kk).toContain("<h1>Арналар</h1>");
    expect(kk).toContain("Сайттағы чат");
    expect(kk).toContain("Жақында");
    for (const english of ["Website chat", "Soon", "platform support"]) expect(kk).not.toContain(english);
  });
});
