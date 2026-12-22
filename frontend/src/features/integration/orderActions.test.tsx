import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
vi.mock("next/navigation", () => ({ useRouter: () => ({ push() {}, refresh() {} }) }));

import { createTranslator } from "next-intl";
import { messagesFor } from "@/i18n/messages";
import { ApiError } from "@/services/api/client";
import { parseConversationDetail, parseConversations, parseOrder } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { loadConversations, loadOrders, type RealReadApi } from "./adapters";
import { RealOrderScreen, RealOrdersScreen } from "./components";
import { orderDraft } from "./orderDraft";
import { RealConversationsScreen } from "./RealConversationsScreen";

const id = "00000000-0000-4000-8000-000000000001";
const customer = "00000000-0000-4000-8000-000000000002";
const dunk = "00000000-0000-4000-8000-000000000011";
const suede = "00000000-0000-4000-8000-000000000012";

function order(overrides: Record<string, unknown> = {}, stock: readonly [string | null, string | null] = ["13.0000", "10.0000"]) {
  return parseOrder({
    id, customer_id: customer, customer_name: "Нурлан А.", status: "NEEDS_ATTENTION", currency: "KZT", version: 1, created_at: "2026-12-20T10:14:00Z", delivery_reference: "KAZPOST-OTHER-319962",
    channel: "TELEGRAM", channel_connected: true, conversation_id: null,
    items: [
      { id: dunk, product_id: dunk, product_name: "Nike Dunk Low", quantity: "2.0000", reserved_quantity: "0.0000", unit_price: "50000.0000", version: 1, available_quantity: stock[0] },
      { id: suede, product_id: suede, product_name: "Puma Suede", quantity: "1.0000", reserved_quantity: "0.0000", unit_price: "25000.0000", version: 1, available_quantity: stock[1] },
    ],
    ...overrides,
  });
}
const show = (value: ReturnType<typeof order>) => withLocale("ru", () => renderToStaticMarkup(<RealOrderScreen model={{ mode: "REAL", order: value }} />));
const button = (markup: string, label: string) => new RegExp(`<button[^>]*>(?:(?!</button>).)*${label}`).exec(markup)?.[0] ?? "";

describe("an order that needs a person", () => {
  it("says everything is in stock and offers to confirm, write or cancel", () => {
    const markup = show(order());
    expect(markup).toContain("Все товары есть в наличии");
    expect(markup).toContain("В наличии 13 шт."); expect(markup).toContain("В наличии 10 шт.");
    expect(button(markup, "Подтвердить и отложить товар")).not.toContain("disabled");
    expect(button(markup, "Написать клиенту")).not.toBe(""); expect(button(markup, "Отменить заказ")).not.toBe("");
    expect(markup).not.toContain("сообщение до клиента не дойдёт");
    expect(markup).toContain(`href="/products?product=${dunk}"`);
  });

  it("explains line by line what is short and does not let the order be confirmed", () => {
    const markup = show(order({}, ["1.0000", "0.0000"]));
    expect(markup).toContain("Не хватает товара");
    expect(markup).toContain("В наличии только 1 шт., нужно 2 шт.");
    expect(markup).toContain("Нет в наличии");
    expect(button(markup, "Подтвердить и отложить товар")).toContain("disabled");
    expect(button(markup, "Отменить заказ")).not.toContain("disabled");
  });

  it("does not call an unrecorded stock zero", () => {
    const markup = show(order({}, [null, "10.0000"]));
    expect(markup).toContain("Остаток не записан"); expect(markup).not.toContain("Нет в наличии");
    expect(button(markup, "Подтвердить и отложить товар")).toContain("disabled");
  });

  it("counts what is already set aside for the order", () => {
    const value = order({}, ["0.0000", "10.0000"]);
    const markup = show({ ...value, items: [{ ...value.items[0], reserved_quantity: "2.0000" }, value.items[1]] });
    expect(markup).toContain("Уже отложено"); expect(markup).toContain("Все товары есть в наличии");
  });

  it("warns that a message will not arrive while the messenger is not connected, with the way to fix it", () => {
    const markup = show(order({ channel_connected: false }));
    expect(markup).toContain("Telegram не подключён: сообщение до клиента не дойдёт"); expect(markup).toContain('href="/integrations"');
    expect(button(markup, "Написать клиенту")).not.toContain("disabled");
  });

  it("does not send a website visitor's order to the messenger settings", () => {
    const markup = show(order({ channel: "WEB", channel_connected: false }));
    expect(markup).toContain("Клиент писал через чат на сайте"); expect(markup).not.toContain('href="/integrations"');
  });

  it("offers no writing when the customer has no messenger", () => {
    const markup = show(order({ channel: null, channel_connected: false }));
    expect(button(markup, "Написать клиенту")).toBe(""); expect(markup).toContain("У клиента нет контакта в мессенджере");
  });

  it.each([["CONFIRMED", "Подтверждён"], ["CANCELLED", "Отменён"]])("a %s order can no longer be settled", (status, word) => {
    const markup = show(order({ status }));
    expect(markup).toContain(word);
    expect(button(markup, "Подтвердить и отложить товар")).toBe(""); expect(button(markup, "Отменить заказ")).toBe("");
    expect(button(markup, "Написать клиенту")).not.toBe("");
    expect(markup).not.toContain("Все товары есть в наличии");
  });

  it("filters the list by cancelled orders", async () => {
    const api = { orders: vi.fn().mockResolvedValue({ items: [], products: [] }) } as unknown as RealReadApi;
    const model = await loadOrders(api, { status: "CANCELLED" });
    expect(vi.mocked(api.orders).mock.calls[0][0]?.get("status")).toBe("CANCELLED");
    expect(withLocale("ru", () => renderToStaticMarkup(<RealOrdersScreen model={model} />))).toContain('href="/orders?status=CANCELLED"');
  });
});

describe("writing to the customer about an order", () => {
  const summary = { id, customer_id: customer, customer_name: "Нурлан А.", channel: "TELEGRAM", status: "OPEN", last_message: null, last_direction: null, last_at: null, run_status: null, active_agent: null, outcome: null, version: 1, updated_at: "2026-12-20T10:42:00Z" };
  const api = (value: ReturnType<typeof order> | Error, connected = true) => ({
    conversations: vi.fn().mockResolvedValue(parseConversations({ items: [summary] })),
    conversation: vi.fn().mockResolvedValue(parseConversationDetail({ conversation: summary, messages: [], runs: [], channel_connected: connected })),
    order: value instanceof Error ? vi.fn().mockRejectedValue(value) : vi.fn().mockResolvedValue(value),
  }) as unknown as RealReadApi;
  const inbox = async (read: RealReadApi, query = { order: id } as Record<string, string>) => {
    const model = await loadConversations(read, query, id);
    return withLocale("ru", () => renderToStaticMarkup(<RealConversationsScreen model={model} />));
  };

  it("names the order and what is missing, in whole sentences", () => {
    const t = createTranslator({ locale: "ru", messages: messagesFor("ru"), namespace: "integration" });
    const text = (value: ReturnType<typeof order>) => orderDraft(t, "ru", value);
    expect(text(order())).toBe("Здравствуйте! Пишем по вашему заказу № KAZPOST-OTHER-319962 от 20 декабря 2026. Подскажите, пожалуйста, заказ ещё актуален?");
    expect(text(order({}, ["0.0000", "10.0000"]))).toBe("Здравствуйте! Пишем по вашему заказу № KAZPOST-OTHER-319962 от 20 декабря 2026. К сожалению, сейчас не хватает: Nike Dunk Low. Подобрать замену или отменить заказ?");
    expect(text(order({ delivery_reference: null, status: "CONFIRMED" }, ["0.0000", "0.0000"]))).toBe("Здравствуйте! Пишем по вашему заказу от 20 декабря 2026.");
  });

  it("puts the draft in the reply field, unsent", async () => {
    const markup = await inbox(api(order()));
    expect(markup).toMatch(/<textarea[^>]*>Здравствуйте! Пишем по вашему заказу № KAZPOST-OTHER-319962/);
    expect(markup).toContain("Черновик");
  });

  it("never puts another customer's order into the chat, and opens the chat when the order cannot be read", async () => {
    expect(await inbox(api(order({ customer_id: dunk })))).toMatch(/<textarea[^>]*><\/textarea>/);
    expect(await inbox(api(new ApiError("gone", 404, null)))).toMatch(/<textarea[^>]*><\/textarea>/);
    const read = api(order());
    await inbox(read, { order: "../me" });
    expect(read.order).not.toHaveBeenCalled();
  });

  it("says before sending that the message will not arrive", async () => {
    const markup = await inbox(api(order(), false));
    expect(markup).toContain("Telegram не подключён: сообщение до клиента не дойдёт"); expect(markup).toContain('href="/integrations"');
    expect(markup).not.toContain("Сообщение уйдёт клиенту напрямую");
    expect(await inbox(api(order(), true))).toContain("Сообщение уйдёт клиенту напрямую в Telegram");
  });
});
