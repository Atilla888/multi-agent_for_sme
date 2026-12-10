import { renderToStaticMarkup } from "react-dom/server";
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { withLocale } from "@/test/intl";
import { ApiError } from "@/services/api/client";
import { parseChannels, type ChannelsDto, type ChannelStatusDto } from "@/services/api/reads";
import { getIntegrationsScreen } from "./adapters/fixtureAdapter";
import { IntegrationsScreen } from "./components/IntegrationsScreen";
import { channelError, orderedChannels } from "./channels/model";
import type { IntegrationsScreenModel } from "./types";

const fakeApi = { channels: vi.fn(), connectChannel: vi.fn(), disconnectChannel: vi.fn() };
vi.mock("@/services/auth/server", async () => {
  const { NextResponse } = await import("next/server");
  return {
    bffJson: async (run: (api: unknown) => Promise<unknown>) => {
      try {
        const result = await run(fakeApi);
        return result instanceof NextResponse ? result : NextResponse.json(result);
      } catch (error) {
        const status = error instanceof ApiError ? error.status : 503;
        return NextResponse.json({ code: "GENERIC" }, { status });
      }
    },
  };
});

const now = new Date("2026-12-10T12:00:00Z");
const off = (channel: ChannelStatusDto["channel"]): ChannelStatusDto => ({ channel, connected: false, account: null, connected_at: null, last_message_at: null, setup: null });
const notConnected: ChannelsDto = { public_url_ready: true, items: [off("TELEGRAM"), off("WHATSAPP"), off("INSTAGRAM")] };
const callbackUrl = "https://abc.trycloudflare.com/webhooks/whatsapp/e24e4dc7-1629-5f51-9c55-3253fb216595";
const verifyToken = "verify-me-123";

function render(model: IntegrationsScreenModel, locale: "en" | "ru" | "kk" = "ru") {
  return withLocale(locale, () => renderToStaticMarkup(<IntegrationsScreen model={model} now={now} />));
}
const ready = (channels: ChannelsDto, canManage = true): IntegrationsScreenModel => ({ state: "ready", channels, canManage });
const visible = (markup: string) => markup.replace(/<[^>]+>/g, " ");

afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("Channels page", () => {
  it("shows Telegram, WhatsApp and Instagram, not connected, with steps and a form each", () => {
    const ru = render(ready(notConnected));
    expect(ru).toContain("<h1>Каналы</h1>");
    for (const name of ["Telegram", "WhatsApp", "Instagram"]) expect(ru).toContain(name);
    expect(ru).not.toContain("Чат на сайте");
    expect(ru.match(/>Не подключено</g)?.length).toBe(3);
    expect(ru.match(/Как получить ключ/g)?.length).toBe(3);
    expect(ru.match(/>Подключить</g)?.length).toBe(3);
    expect(ru).toContain("Покупатели пишут вашему боту в Telegram — ассистент отвечает сам.");
    expect(ru).toContain("Откройте @BotFather в Telegram.");
    expect(ru).toContain("Отправьте ему команду /newbot.");
    for (const label of ["Токен бота", "Phone number ID", "Токен доступа", "App secret"]) expect(ru).toContain(`>${label}<`);
    // Keys are typed like passwords and never remembered by the browser.
    expect(ru.match(/type="password"/g)?.length).toBe(6);
    expect(ru).toMatch(/<form[^>]*autocomplete="off"/i);
    expect(ru).not.toMatch(/>Отключить<|Последний шаг/);
  });

  it("speaks English and Kazakh too", () => {
    expect(render(ready(notConnected), "en")).toContain("How to get the key");
    const kk = render(ready(notConnected), "kk");
    expect(kk).toContain("<h1>Арналар</h1>");
    expect(kk).toContain("Кілтті қалай алуға болады");
    for (const english of ["How to get the key", "Not connected", "Connect<"]) expect(kk).not.toContain(english);
  });

  it("shows a connected channel's account, last message and a disconnect button, without the form", () => {
    const telegram: ChannelStatusDto = { channel: "TELEGRAM", connected: true, account: "@sneaker_bot", connected_at: "2026-12-10T08:00:00Z", last_message_at: "2026-12-10T09:30:00Z", setup: null };
    const ru = render(ready({ ...notConnected, items: [telegram, off("WHATSAPP"), off("INSTAGRAM")] }));
    expect(ru).toContain(">Подключено<");
    expect(ru).toContain("@sneaker_bot");
    expect(ru).toContain("Последнее сообщение: сегодня в 14:30");
    expect(ru).toContain(">Отключить<");
    expect(ru.match(/Как получить ключ/g)?.length).toBe(2);
    expect(ru).not.toContain("Токен бота");
    for (const raw of ["2026-12-10T", "TELEGRAM", "connected_at"]) expect(visible(ru)).not.toContain(raw);
  });

  it("gives WhatsApp's last step in Meta with both values and a copy button each", () => {
    const whatsapp: ChannelStatusDto = { channel: "WHATSAPP", connected: true, account: "+7 701 123 45 67", connected_at: "2026-12-10T08:00:00Z", last_message_at: null, setup: { callback_url: callbackUrl, verify_token: verifyToken } };
    const ru = render(ready({ ...notConnected, items: [off("TELEGRAM"), whatsapp, off("INSTAGRAM")] }));
    expect(ru).toContain("Последний шаг — в Meta");
    expect(ru).toContain("+7 701 123 45 67");
    expect(ru).toContain("Сообщений через этот канал пока не было.");
    expect(ru).toContain(`value="${callbackUrl}"`);
    expect(ru).toContain(`value="${verifyToken}"`);
    expect(ru).toContain(">Callback URL<");
    expect(ru).toContain(">Verify token<");
    expect(ru.match(/>Копировать</g)?.length).toBe(2);
    expect(ru).toContain("Verify and save");
    expect(ru).toContain("«messages»");
  });

  it("folds the Meta step away once messages arrive", () => {
    const instagram: ChannelStatusDto = { channel: "INSTAGRAM", connected: true, account: "@sneakershop.kz", connected_at: "2026-12-01T08:00:00Z", last_message_at: "2026-12-09T09:30:00Z", setup: { callback_url: callbackUrl, verify_token: verifyToken } };
    const ru = render(ready({ ...notConnected, items: [off("TELEGRAM"), off("WHATSAPP"), instagram] }));
    expect(ru).toContain("<details");
    expect(ru).toContain("Данные для Meta");
    expect(ru).toContain("Последнее сообщение: вчера в 14:30");
  });

  it("says to contact support when the platform has no public address yet, and still lets Telegram connect", () => {
    const whatsapp: ChannelStatusDto = { channel: "WHATSAPP", connected: true, account: "+7 701 123 45 67", connected_at: null, last_message_at: null, setup: { callback_url: null, verify_token: verifyToken } };
    const ru = render(ready({ public_url_ready: false, items: [off("TELEGRAM"), whatsapp, off("INSTAGRAM")] }));
    expect(ru).toContain("Платформа ещё не получила публичный адрес — обратитесь в поддержку.");
    expect(ru).not.toContain(verifyToken);
    expect(ru).not.toContain(">Копировать<");
    expect(ru).toContain("Откройте @BotFather в Telegram.");
    expect(visible(ru)).not.toMatch(/webhook|endpoint/i);
  });

  it("shows staff the status but no forms", () => {
    const telegram: ChannelStatusDto = { channel: "TELEGRAM", connected: true, account: "@sneaker_bot", connected_at: null, last_message_at: null, setup: null };
    const ru = render(ready({ ...notConnected, items: [telegram, off("WHATSAPP"), off("INSTAGRAM")] }, false));
    expect(ru).toContain("Подключать каналы может только владелец");
    expect(ru).toContain("@sneaker_bot");
    expect(ru).not.toMatch(/<form|<input|>Подключить<|>Отключить<|Как получить ключ/);
  });

  it("shows calm notices when the list cannot be read or is owner-only", () => {
    expect(render({ state: "unavailable" })).toContain("Не удалось загрузить каналы");
    expect(render({ state: "owner-only" })).toContain("Подключать каналы может только владелец");
  });

  it("the design preview claims no connection and makes no network calls", () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const markup = render(getIntegrationsScreen(), "en");
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(markup).not.toMatch(/>Connected<|Disconnect/);
  });
});

describe("channel errors", () => {
  it("maps backend codes and statuses to the page's plain codes", () => {
    expect(channelError(400, { code: "INVALID_TOKEN" })).toBe("INVALID_TOKEN");
    expect(channelError(409, { detail: { code: "ALREADY_CONNECTED_ELSEWHERE" } })).toBe("ALREADY_CONNECTED_ELSEWHERE");
    expect(channelError(502, { code: "CHANNEL_UNREACHABLE" })).toBe("CHANNEL_UNREACHABLE");
    expect(channelError(422, { code: "validation-error" })).toBe("VALIDATION_ERROR");
    expect(channelError(422, { code: "EMPTY_FIELD" })).toBe("EMPTY_FIELD");
    expect(channelError(403, { code: "permission-denied" })).toBe("OWNER_ONLY");
    expect(channelError(401, null)).toBe("SESSION_ENDED");
    expect(channelError(503, null)).toBe("UNAVAILABLE");
  });

  it("words every code in plain Russian", async () => {
    const { administration } = await import("@/i18n/messages/administration");
    const errors = administration.ru.integrations.errors;
    expect(errors.INVALID_TOKEN).toBe("Ключ не подошёл. Проверьте, что скопировали его целиком.");
    expect(errors.ALREADY_CONNECTED_ELSEWHERE).toBe("Этот аккаунт уже подключён к другому магазину.");
    expect(errors.CHANNEL_UNREACHABLE).toBe("Не удалось связаться с {service}. Попробуйте ещё раз.");
    expect(errors.OWNER_ONLY).toBe("Подключать каналы может только владелец.");
  });
});

describe("channel list parsing", () => {
  it("reads the three channels and keeps them in a fixed order", () => {
    const parsed = parseChannels({ public_url_ready: true, items: [
      { channel: "INSTAGRAM", connected: false, account: null, connected_at: null, last_message_at: null, setup: null },
      { channel: "TELEGRAM", connected: true, account: "@sneaker_bot", connected_at: "2026-12-10T08:00:00Z", last_message_at: null, setup: null },
    ] });
    expect(orderedChannels(parsed).map((item) => [item.channel, item.connected])).toEqual([["TELEGRAM", true], ["WHATSAPP", false], ["INSTAGRAM", false]]);
  });

  it("rejects an unknown channel or a malformed answer", () => {
    expect(() => parseChannels({ public_url_ready: true, items: [{ channel: "WEB", connected: false }] })).toThrow(ApiError);
    expect(() => parseChannels({ items: [] })).toThrow(ApiError);
  });
});

describe("channel BFF routes", () => {
  const context = (channel: string) => ({ params: Promise.resolve({ channel }) });
  const post = (body: unknown) => new NextRequest("http://127.0.0.1:3000/api/channels/x", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

  it("rejects a channel outside Telegram, WhatsApp and Instagram", async () => {
    const { POST, DELETE } = await import("@/app/api/channels/[channel]/route");
    for (const name of ["web", "TELEGRAM", "facebook", "..%2Fbusiness"]) {
      expect((await POST(post({ bot_token: "x" }), context(name))).status).toBe(404);
      expect((await DELETE(post({}), context(name))).status).toBe(404);
    }
    expect(fakeApi.connectChannel).not.toHaveBeenCalled();
    expect(fakeApi.disconnectChannel).not.toHaveBeenCalled();
  });

  it("trims the keys, passes only the channel's own fields, and rejects empty or too long ones", async () => {
    const { POST } = await import("@/app/api/channels/[channel]/route");
    fakeApi.connectChannel.mockResolvedValue({ channel: "WHATSAPP", connected: true, account: "+7 701 123 45 67", connected_at: null, last_message_at: null, setup: null });
    const ok = await POST(post({ phone_number_id: " 123 ", access_token: "token", app_secret: "secret", extra: "dropped" }), context("whatsapp"));
    expect(ok.status).toBe(200);
    expect(fakeApi.connectChannel).toHaveBeenCalledWith({ channel: "WHATSAPP", phone_number_id: "123", access_token: "token", app_secret: "secret" });
    const answer = JSON.stringify(await ok.json());
    expect(answer).not.toContain("secret");
    expect(answer).not.toContain("token\"");

    const empty = await POST(post({ bot_token: "   " }), context("telegram"));
    expect(empty.status).toBe(422);
    expect(await empty.json()).toEqual({ code: "EMPTY_FIELD" });
    const long = await POST(post({ access_token: "a".repeat(4097), app_secret: "s" }), context("instagram"));
    expect(await long.json()).toEqual({ code: "TOO_LONG" });
    expect(fakeApi.connectChannel).toHaveBeenCalledTimes(1);
  });

  it("passes the backend's channel codes through, including the 502 one", async () => {
    const { POST, DELETE } = await import("@/app/api/channels/[channel]/route");
    fakeApi.connectChannel.mockRejectedValueOnce(new ApiError("failed", 502, null, { code: "CHANNEL_UNREACHABLE", message: "telegram said no to 123:ABC" }));
    const unreachable = await POST(post({ bot_token: "123:ABC" }), context("telegram"));
    expect(unreachable.status).toBe(502);
    expect(await unreachable.json()).toEqual({ code: "CHANNEL_UNREACHABLE" });

    fakeApi.connectChannel.mockRejectedValueOnce(new ApiError("failed", 409, null, { detail: { code: "ALREADY_CONNECTED_ELSEWHERE" } }));
    expect(await (await POST(post({ bot_token: "123:ABC" }), context("telegram"))).json()).toEqual({ code: "ALREADY_CONNECTED_ELSEWHERE" });

    fakeApi.disconnectChannel.mockResolvedValueOnce({ disconnected: true });
    const removed = await DELETE(post({}), context("instagram"));
    expect(await removed.json()).toEqual({ disconnected: true });
    expect(fakeApi.disconnectChannel).toHaveBeenCalledWith("INSTAGRAM");
  });
});
