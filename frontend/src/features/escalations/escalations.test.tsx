import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { parseConversations, parseOrders } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { getEscalationsFixtureScreen } from "./adapters/fixtureAdapter";
import { loadEscalations, unavailableEscalations, type EscalationsReadApi } from "./adapters/liveAdapter";
import { EscalationsScreen } from "./components/EscalationsScreen";

const now = new Date("2026-12-10T12:00:00+05:00");
const conversation = (id: string, overrides: Record<string, unknown>) => ({
  id, customer_id: "00000000-0000-4000-8000-0000000000aa", customer_name: "Айгерим", channel: "TELEGRAM", status: "ESCALATED",
  last_message: "Есть ли 42 размер?", last_direction: "INBOUND", last_at: "2026-12-10T14:20:00+05:00", run_status: "WAITING_HUMAN",
  active_agent: "Support", outcome: null, version: 3, updated_at: "2026-12-10T14:20:00+05:00", ...overrides,
});
const first = "00000000-0000-4000-8000-000000000001";
const second = "00000000-0000-4000-8000-000000000002";
const third = "00000000-0000-4000-8000-000000000003";
const conversations = parseConversations({ items: [
  conversation(second, { customer_name: null, channel: "WEB", last_message: null, last_at: "2026-12-09T18:05:00+05:00" }),
  conversation(first, { last_at: "2026-12-10T09:20:00Z" }),
  conversation(third, { customer_name: "Ерлан", channel: "WHATSAPP", last_at: "2026-11-28T13:05:00+05:00", last_message: "Где мой заказ?" }),
] });

const orderId = "00000000-0000-4000-8000-0000000000b1";
const waitingOrders = parseOrders({ items: [{ id: orderId, customer_id: first, customer_name: "Нурлан А.", channel: "TELEGRAM", external_user_id: null, status: "NEEDS_ATTENTION", currency: "KZT", total_amount: "125000.0000", total_quantity: "2.0000", reserved_quantity: "0.0000", item_summary: "Nike Dunk Low × 1", version: 1, created_at: "2026-03-20T10:14:00Z", updated_at: "2026-03-20T10:14:00Z", delivery_reference: "KAZPOST-OTHER-319962" }] });
const noOrders = parseOrders({ items: [] });

function apiMock(items = conversations, orders = noOrders, orderCount = orders.items.length): EscalationsReadApi {
  return { conversations: vi.fn().mockResolvedValue(items), orders: vi.fn().mockResolvedValue(orders), attention: vi.fn().mockResolvedValue({ conversations: items.length, orders: orderCount, total: items.length + orderCount }) };
}
async function liveMarkup(locale: "en" | "ru" | "kk" = "ru", items = conversations) {
  const model = await loadEscalations(apiMock(items), now);
  return withLocale(locale, () => renderToStaticMarkup(<EscalationsScreen model={model} />));
}

describe("Needs attention (live)", () => {
  it("asks the backend only for escalated conversations, newest first", async () => {
    const api = apiMock();
    const model = await loadEscalations(api, now);
    expect(api.conversations).toHaveBeenCalledWith("ESCALATED");
    expect(model.mode).toBe("live");
    expect(model.items.map((item) => item.conversationId)).toEqual([first, second, third]);
  });

  it("drops anything that is not escalated", async () => {
    const mixed = parseConversations({ items: [conversation(first, {}), conversation(second, { status: "OPEN" })] });
    expect((await loadEscalations(apiMock(mixed), now)).items.map((item) => item.conversationId)).toEqual([first]);
  });

  it("shows name, channel, last message and a plain time, with one reply link per row", async () => {
    const markup = await liveMarkup("ru");
    expect(markup).toContain("<h1>Требует внимания</h1>");
    expect(markup).toContain("Айгерим");
    expect(markup).toContain("Telegram · сегодня в 14:20");
    expect(markup).toContain("Есть ли 42 размер?");
    expect(markup).toContain("Покупатель");
    expect(markup).toContain("Чат на сайте · вчера в 18:05");
    expect(markup).toContain("Сообщений пока нет");
    expect(markup).toContain("WhatsApp · 28 ноября, 13:05");
    expect(markup).toContain(`href="/conversations/${first}"`);
    expect(markup.match(/>Ответить клиенту</g)?.length).toBe(3);
    expect(markup).not.toMatch(/<button|disabled|Пример данных|Реальные данные/);
  });

  it("uses no technical or invented wording", async () => {
    const markup = await liveMarkup("ru");
    for (const text of ["ESC-", "ORD-", "c-42", "Назначить сотрудника", "Записать решение", "Ожидают", "Решённые", "Что неясно", "Чего не делать", "Не действуйте", "агент поддержки", "Обращение", first]) {
      expect(markup.replaceAll(`/conversations/${first}`, "")).not.toContain(text);
    }
  });

  it("says plainly when nothing is waiting", async () => {
    const markup = await liveMarkup("ru", []);
    expect(markup).toContain("Пока ничего не требует вашего внимания");
    expect(markup).toContain("Сюда попадают диалоги, где ассистенту нужна помощь человека, и заказы, которые нужно подтвердить или отменить.");
    expect(markup).not.toContain("Ответить клиенту");
  });

  it("lists orders that need a person next to the conversations, whatever their date", async () => {
    const api = apiMock(conversations, waitingOrders, 760);
    const model = await loadEscalations(api, now);
    const query = vi.mocked(api.orders).mock.calls[0][0];
    expect(query?.get("status")).toBe("NEEDS_ATTENTION");
    expect([...(query?.keys() ?? [])].sort()).toEqual(["limit", "status"]);
    const markup = withLocale("ru", () => renderToStaticMarkup(<EscalationsScreen model={model} />));
    expect(markup).toContain("Заказ № KAZPOST-OTHER-319962"); expect(markup).toContain("Нурлан А."); expect(markup).toContain("Nike Dunk Low × 1");
    expect(markup).toMatch(/125\s000\s₸/); expect(markup).toContain("20 марта, 15:14");
    expect(markup).toContain(`href="/orders/${orderId}"`); expect(markup).toContain(">Открыть заказ<");
    expect(markup).toContain('href="/orders?status=NEEDS_ATTENTION"'); expect(markup).toContain("Все 760 заказов");
  });

  it("is not empty when only orders are waiting", async () => {
    const model = await loadEscalations(apiMock([], waitingOrders), now);
    const markup = withLocale("ru", () => renderToStaticMarkup(<EscalationsScreen model={model} />));
    expect(markup).not.toContain("Пока ничего не требует вашего внимания");
  });

  it("keeps a failed read apart from an empty list", () => {
    const markup = withLocale("ru", () => renderToStaticMarkup(<EscalationsScreen model={unavailableEscalations(now)} />));
    expect(markup).toContain("Не удалось загрузить список");
    expect(markup).not.toContain("Пока ничего не требует вашего внимания");
  });

  it("speaks English and Kazakh", async () => {
    const en = await liveMarkup("en");
    expect(en).toContain("Telegram · today at 14:20");
    expect(en).toContain("Website chat · yesterday at 18:05");
    expect(en).toContain("Reply to customer");
    const kk = await liveMarkup("kk");
    expect(kk).toContain("Қарау керек");
    expect(kk).toContain("Сайттағы чат · кеше 18:05");
    expect(kk).toContain("Клиентке жауап беру");
    expect(kk).not.toContain("Reply to customer");
  });
});

describe("Needs attention (local preview)", () => {
  it("marks the sample list as sample data", () => {
    const markup = renderToStaticMarkup(<EscalationsScreen model={getEscalationsFixtureScreen()} />);
    expect(markup).toContain("Sample data");
    expect(markup).toContain("Amina S.");
    expect(markup).toContain('href="/conversations/c-42"');
  });

  it("can show the empty preview", () => {
    expect(renderToStaticMarkup(<EscalationsScreen model={getEscalationsFixtureScreen("empty")} />)).toContain("Nothing needs your attention right now");
  });
});
