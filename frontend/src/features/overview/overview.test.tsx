import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { withLocale } from "@/test/intl";
import type { ChannelsDto, ConversationSummaryDto, OrderPageDto, SalesDto } from "@/services/api/reads";
import { loadHome, sampleHome, setupDone, type HomeModel } from "./overview";
import { OverviewScreen } from "./OverviewScreen";

const id = "00000000-0000-4000-8000-000000000001";

function sales(target: SalesDto["target_definition"], values: Record<string, string>): SalesDto {
  return { series: Object.entries(values).map(([day, value]) => ({ period: `${day}T00:00:00Z`, currency: "KZT", value })), target_definition: target, included_statuses: ["CONFIRMED"], event_timestamp: "orders.created_at", cutoff: "2026-12-10T00:00:00Z", as_of: "2026-12-10T00:00:00Z", granularity: "DAY", currency_scope: "PER_CURRENCY", product_id: null };
}

const escalated: ConversationSummaryDto = { id, customer_id: id, customer_name: "Айгерим", channel: "TELEGRAM", status: "ESCALATED", last_message: "Можно обменять 42 на 43?", last_direction: "INBOUND", last_at: "2026-12-10T09:15:00Z", run_status: "WAITING_HUMAN", active_agent: "Support", outcome: null, version: 1, updated_at: "2026-12-10T09:15:00Z" };

const waitingOrder = { id: "00000000-0000-4000-8000-000000000009", customer_id: id, customer_name: "Нурлан А.", channel: "TELEGRAM", external_user_id: null, status: "NEEDS_ATTENTION", currency: "KZT", total_amount: "125000.0000", total_quantity: "2.0000", reserved_quantity: "0.0000", item_summary: "Nike Dunk Low × 1, Puma Suede × 1", version: 1, created_at: "2026-03-20T10:14:00Z", updated_at: "2026-03-20T10:14:00Z", delivery_reference: "KAZPOST-OTHER-319962" };

function api(channels: () => Promise<ChannelsDto> = async () => ({ public_url_ready: true, items: [] })) {
  const orders = { items: [{ id, customer_id: id, customer_name: "Данияр", channel: null, external_user_id: null, status: "CONFIRMED", currency: "KZT", total_amount: "67400.0000", total_quantity: "1.0000", reserved_quantity: "0.0000", item_summary: "Nike Air Force 1 '07, белый, размер 43", version: 1, created_at: "2025-12-30T17:54:00Z", updated_at: "2025-12-30T17:54:00Z" }], products: [] } as unknown as OrderPageDto;
  return {
    assistantKnowledge: vi.fn().mockResolvedValue({ products: 1089, in_stock: 898, stock_updated_at: "2026-12-10T07:22:00Z", sales: 2, rules: 5, last_sale_at: null }),
    rules: vi.fn().mockResolvedValue([{ id, question: "Доставка по городу", answer: "…", updated_at: null }, { id, question: "Свой вопрос", answer: "…", updated_at: null }]),
    conversations: vi.fn(async (status?: string) => status === "ESCALATED" ? [escalated] : []),
    channels: vi.fn(channels),
    attention: vi.fn().mockResolvedValue({ conversations: 1, orders: 760, total: 761 }),
    orders: vi.fn(async (query?: URLSearchParams) => query?.get("status") === "NEEDS_ATTENTION" ? { items: [waitingOrder], products: [] } as unknown as OrderPageDto : orders),
    sales: vi.fn(async (query: URLSearchParams) => query.get("target") === "CONFIRMED_ORDER_VALUE"
      ? sales("CONFIRMED_ORDER_VALUE", { "2025-10-01": "1000.0000", "2025-12-01": "50000.0000", "2025-12-30": "67400.0000" })
      : sales("CONFIRMED_ORDER_UNITS", { "2025-10-01": "1.0000", "2025-12-01": "1.0000", "2025-12-30": "1.0000" })),
  };
}

describe("Home", () => {
  it("reads the shop's own data: setup, cases, last 30 days of sales and latest orders", async () => {
    const model = await loadHome(api(), new Date("2026-12-10T10:00:00Z"));
    expect(model.setup).toMatchObject({ products: 1089, inStock: 898, answered: 1, questions: 7, channelWorks: false });
    expect(model.attention.conversations.map((item) => item.customer)).toEqual(["Айгерим"]);
    expect(model.sales).toEqual({ from: "2025-12-01", to: "2025-12-30", revenue: 117400, units: 2, currency: "KZT" });
    expect(model.recentOrders[0]).toMatchObject({ customer: "Данияр", total: 67400 });
  });

  it("shows owner words only: no ids, raw amounts or sample tag", async () => {
    const model = await loadHome(api(), new Date("2026-12-10T10:00:00Z"));
    const markup = withLocale("ru", () => renderToStaticMarkup(<OverviewScreen model={model} />));
    expect(markup).toMatch(/1\s089 товаров, 898 в наличии/);
    for (const text of ["С чего начать", "Отвечено 1 из 7", "Подключите мессенджер", "Telegram, WhatsApp или Instagram — чтобы ассистент начал отвечать", "Требует внимания", "Айгерим", "Последние заказы", "Данияр", "Подтверждён"]) expect(markup).toContain(text);
    expect(markup).toMatch(/67\s400\s₸/);
    for (const text of [`>${id}<`, "67400.0000", "CONFIRMED", "Пример", "ORD-"]) expect(markup).not.toContain(text);
    expect(markup).toContain(`href="/conversations/${id}"`);
    expect(markup).toContain(`href="/orders/${id}"`);
  });

  it("counts orders that need a person, however old, and links to each and to all of them", async () => {
    const model = await loadHome(api(), new Date("2026-12-10T10:00:00Z"));
    expect(model.attention).toMatchObject({ conversationCount: 1, orderCount: 760 });
    expect(model.attention.orders.map((order) => order.id)).toEqual([waitingOrder.id]);
    const markup = withLocale("ru", () => renderToStaticMarkup(<OverviewScreen model={model} />));
    expect(markup).toMatch(/Требует внимания <span class="overview-count">761</);
    expect(markup).not.toContain("Сейчас ничего не требует вашего внимания.");
    expect(markup).toContain(`href="/orders/${waitingOrder.id}"`);
    expect(markup).toContain("№ KAZPOST-OTHER-319962");
    expect(markup).toContain('href="/orders?status=NEEDS_ATTENTION"');
    expect(markup).toContain("Все 760 заказов");
    expect(markup).not.toContain("2026-03-20");
  });

  it("calls the same order status by the same words as the orders list", async () => {
    const waiting = { ...sampleHome(), recentOrders: [{ ...sampleHome().recentOrders[0], status: "NEEDS_ATTENTION" as const }, { ...sampleHome().recentOrders[0], id, status: "CANCELLED" as const }] };
    const markup = withLocale("ru", () => renderToStaticMarkup(<OverviewScreen model={waiting} />));
    expect(markup).toContain("Нужен сотрудник"); expect(markup).toContain("Отменён"); expect(markup).not.toContain("Нужна проверка");
  });

  it("marks the messenger step done once any channel is connected, and treats a failed read as not connected", async () => {
    const telegram = { channel: "TELEGRAM" as const, connected: false, account: null, connected_at: null, last_message_at: null, setup: null };
    const connected = await loadHome(api(async () => ({ public_url_ready: false, items: [telegram, { ...telegram, channel: "INSTAGRAM", connected: true, account: "@sneakershop.kz" }] })), new Date("2026-12-10T10:00:00Z"));
    expect(connected.setup.channelWorks).toBe(true);
    const none = await loadHome(api(async () => ({ public_url_ready: true, items: [telegram] })), new Date("2026-12-10T10:00:00Z"));
    expect(none.setup.channelWorks).toBe(false);
    const failed = await loadHome(api(async () => { throw new Error("down"); }), new Date("2026-12-10T10:00:00Z"));
    expect(failed.setup.channelWorks).toBe(false);
    expect(failed.setup.products).toBe(1089);
  });

  it("folds the steps into one line once everything is set up", () => {
    const ready: HomeModel = { ...sampleHome(), source: "live", setup: { ...sampleHome().setup, answered: 7, channelWorks: true } };
    expect(setupDone(ready.setup)).toBe(true);
    const markup = withLocale("ru", () => renderToStaticMarkup(<OverviewScreen model={ready} />));
    expect(markup).toContain("Ассистент настроен и отвечает покупателям.");
    expect(markup).not.toContain("С чего начать");
  });

  it("says plainly when there is nothing to show", () => {
    const empty: HomeModel = { ...sampleHome(), source: "live", attention: { conversationCount: 0, orderCount: 0, conversations: [], orders: [] }, sales: null, recentOrders: [] };
    const markup = withLocale("ru", () => renderToStaticMarkup(<OverviewScreen model={empty} />));
    expect(markup).toContain("Сейчас ничего не требует вашего внимания.");
    expect(markup).toContain("Продаж пока нет.");
    expect(markup).toContain("Заказов пока нет.");
  });
});
