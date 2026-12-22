import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
vi.mock("next/navigation", () => ({ useRouter: () => ({ push() {}, refresh() {} }) }));

import { ApiError } from "@/services/api/client";
import { parseCustomer, parseCustomers, parseOrder, parseOrders } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { loadCustomers, loadOrders, type RealReadApi } from "./adapters";
import { ReadError, RealCustomerScreen, RealCustomersScreen, RealOrderScreen, RealOrdersScreen } from "./components";

const id = "00000000-0000-4000-8000-000000000001";

describe("live reads", () => {
  it("preserves Next.js redirect errors and maps an unavailable backend distinctly", () => {
    expect(() => ReadError({ title: "Products", error: new Error("NEXT_REDIRECT") })).toThrow();
    const markup = renderToStaticMarkup(<ReadError title="Products" error={new ApiError("unavailable", 503, "request-1")} />);
    expect(markup).toContain("be loaded right now");
    expect(markup).not.toContain("12.3400");
  });
});

describe("live reads in Russian and Kazakh", () => {
  const order = parseOrder({ id, customer_id: id, customer_name: "Дамир Ш.", status: "CONFIRMED", currency: "KZT", version: 2, created_at: "2025-12-30T17:54:00Z", delivery_reference: null, items: [{ id, product_id: id, product_name: "Nike Air Force 1 '07, белый, размер 42", quantity: "1.0000", reserved_quantity: "0.0000", unit_price: "67400.0000", version: 1 }] });

  it("shows the order in an owner's words: names, money, date and status, no codes", () => {
    const ru = withLocale("ru", () => renderToStaticMarkup(<RealOrderScreen model={{ mode: "REAL", order }} />));
    expect(ru).toContain("Заказ от 30 декабря 2025");
    expect(ru).toContain("30 декабря 2025, 22:54");
    expect(ru).toContain("Подтверждён");
    expect(ru).toContain("Дамир Ш."); expect(ru).toContain(`href="/customers/${id}"`);
    expect(ru).toContain("Nike Air Force 1 &#x27;07, белый, размер 42"); expect(ru).toMatch(/1 шт\. · 67\s400\s₸/); expect(ru).toContain("Итого");
    for (const technical of [`>${id}<`, "CONFIRMED", "Версия", ".0000", "KZT", "2025-12-30T", "запрещено правилами", "ID клиента", "ID товара"]) expect(ru).not.toContain(technical);
    const numbered = withLocale("ru", () => renderToStaticMarkup(<RealOrderScreen model={{ mode: "REAL", order: { ...order, delivery_reference: "056313" } }} />));
    expect(numbered).toContain("Заказ № 056313");
  });

  it("translates the live customer and order", () => {
    const customer = { mode: "REAL", customer: parseCustomer({ id, display_name: null, version: 2, orders: [{ id, customer_id: id, customer_name: null, channel: null, external_user_id: null, status: "CONFIRMED", currency: "KZT", total_amount: "99980.0000", total_quantity: "2.0000", reserved_quantity: "0.0000", item_summary: "Nike Dunk × 2", version: 1, created_at: "2025-12-30T17:54:00Z", updated_at: "2025-12-30T17:54:00Z", delivery_reference: "056313" }] }) } as const;
    const ru = withLocale("ru", () => renderToStaticMarkup(<><RealCustomerScreen model={customer} /><RealOrderScreen model={{ mode: "REAL", order }} /></>));
    const kk = withLocale("kk", () => renderToStaticMarkup(<><RealCustomerScreen model={customer} /><RealOrderScreen model={{ mode: "REAL", order }} /></>));
    expect(ru).toContain("Имя не указано"); expect(ru).toContain("Заказ от 30 декабря 2025"); expect(ru).toContain("К списку заказов"); expect(ru).toMatch(/99\s980\s₸/);
    expect(kk).toContain("Аты көрсетілмеген"); expect(kk).toContain("Тапсырыстар тізіміне оралу"); expect(kk).toContain("Расталды");
    for (const markup of [ru, kk]) {
      expect(markup).toMatch(/67\s400\s₸/);
      for (const technical of ["ID клиента", "Клиент ID", "Версия записи", "Жазба версиясы", "Не указан", "Не привязан", "UUID", ".0000", "KZT"]) expect(markup).not.toContain(technical);
      for (const english of ["Name not provided", "Customer ID", "Record version", "blocked by policy", "Delivery reference", "None yet", "Back to orders", "Ordered"]) expect(markup).not.toContain(english);
    }
  });

  it("lists orders by date and customer, with one status word for filter and badge", async () => {
    const summary = { id, customer_id: id, customer_name: "Дамир Ш.", channel: null, external_user_id: null, status: "CONFIRMED", currency: "KZT", total_amount: "67400.0000", total_quantity: "1.0000", reserved_quantity: "0.0000", item_summary: "Nike Air Force 1 × 1", version: 1, created_at: "2025-12-30T17:54:00Z", updated_at: "2025-12-30T17:54:00Z", delivery_reference: "056313" };
    const api = { orders: vi.fn().mockResolvedValue(parseOrders({ items: Array.from({ length: 51 }, () => summary) })) } as unknown as RealReadApi;
    const model = await loadOrders(api, { q: "air force", page: "2" });
    expect(vi.mocked(api.orders).mock.calls[0][0]?.get("offset")).toBe("50");
    expect(model.items).toHaveLength(50); expect(model.hasMore).toBe(true);
    const ru = withLocale("ru", () => renderToStaticMarkup(<RealOrdersScreen model={model} />));
    expect(ru).toContain("30 декабря 2025, 22:54"); expect(ru).toContain("Дамир Ш."); expect(ru).toMatch(/67\s400\s₸/); expect(ru).toContain("№ 056313");
    expect(ru).toContain("Имя клиента или товар");
    expect(ru.split("Подтверждён").length).toBeGreaterThan(2); // filter chip and row badges use the same word
    expect(ru).not.toContain("Подтверждено");
    expect(ru).toContain("page=3"); expect(ru).toContain('href="/orders?q=air+force"');
    for (const technical of [`>${id.slice(0, 8)}`, `>${id}<`, ".0000", "KZT", "Резерв склада", "ID заказа", "Создать заказ"]) expect(ru).not.toContain(technical);
  });

  it("lists customers with an order count and no IDs", async () => {
    const api = { customers: vi.fn().mockResolvedValue(parseCustomers({ items: [{ id, display_name: "Айгерим К.", channel: null, external_user_id: null, conversation_count: 0, order_count: 3, version: 1, created_at: "2025-12-30T17:54:00Z", updated_at: "2025-12-30T17:54:00Z" }] })) } as unknown as RealReadApi;
    const model = await loadCustomers(api, {});
    expect(model.hasMore).toBe(false);
    const ru = withLocale("ru", () => renderToStaticMarkup(<RealCustomersScreen model={model} />));
    expect(ru).toContain("Айгерим К."); expect(ru).toContain("3 заказа"); expect(ru).toContain('placeholder="Имя клиента"');
    expect(ru).not.toContain(`>${id}<`); expect(ru).not.toContain("ID клиента");
  });

  it("words a missing record plainly", () => {
    const ru = withLocale("ru", () => renderToStaticMarkup(<ReadError title="Order" error={new ApiError("bad", 422, null)} />));
    expect(ru).toContain("Запись не найдена"); expect(ru).toContain("Возможно, её удалили или ссылка устарела.");
    expect(ru).not.toContain("Вместо недостающих данных");
  });

  it("translates read errors", () => {
    const ru = withLocale("ru", () => renderToStaticMarkup(<ReadError title="Analytics" error={new ApiError("unavailable", 503, "request-1")} />));
    const kk = withLocale("kk", () => renderToStaticMarkup(<ReadError title="Inbox" error={new ApiError("expired", 401, "request-2")} />));
    expect(ru).toContain("Отчёты"); expect(ru).toContain("Сейчас не удаётся загрузить данные"); expect(ru).toContain("Код запроса: request-1");
    expect(kk).toContain("Кіріс хабарлар"); expect(kk).toContain("Сеансыңыз аяқталды"); expect(kk).toContain("Сұрау коды: request-2");
    for (const markup of [ru, kk]) for (const english of ["be loaded right now", "Your session has ended", "Please refresh", "Reference:", "Reports", "Inbox"]) expect(markup).not.toContain(english);
  });
});
