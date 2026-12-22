import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { parseCatalog } from "@/services/api/reads";
import { withLocale } from "@/test/intl";
import { loadCatalog, stockRedirect, type RealReadApi } from "./adapters";
import { RealCatalogScreen } from "./components";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const item = (n: number, available: string | null, overrides: Record<string, unknown> = {}) => ({ id: id(n), name: `Кроссовки ${n}`, unit_price: "67400.0000", currency: "KZT", active: true, available_quantity: available, reserved_quantity: available === null ? null : "3.0000", observed_at: available === null ? null : "2026-12-10T07:22:00Z", ...overrides });
const page = (items: unknown[], counts = { all: 1089, low: 140, out: 192 }) => parseCatalog({ items, counts, low_stock_max: 2 });
const apiWith = (result: ReturnType<typeof page>) => ({ catalog: vi.fn().mockResolvedValue(result) }) as unknown as RealReadApi;
const query = (api: RealReadApi) => vi.mocked(api.catalog).mock.calls[0][0];
async function show(api: RealReadApi, search: Record<string, string> = {}, locale: "ru" | "kk" | "en" = "ru") {
  const model = await loadCatalog(api, search);
  return withLocale(locale, () => renderToStaticMarkup(<RealCatalogScreen model={model} />));
}

describe("products and stock on one screen", () => {
  it("lists the shop's products straight away, with price, stock, reserved and last update", async () => {
    const api = apiWith(page([item(1, "20.0000")]));
    const markup = await show(api);
    expect(Object.fromEntries(query(api))).toEqual({ limit: "51", offset: "0" });
    expect(markup).toContain("<h1>Товары и склад</h1>");
    for (const text of ["Цена", "В наличии", "Отложено", "Обновлено", "Кроссовки 1", "10 декабря 2026, 12:22"]) expect(markup).toContain(text);
    expect(markup).not.toContain("col-secondary"); // nothing is dropped on a narrow screen
    expect(markup).toMatch(/67\s400\s₸/); expect(markup).toContain(">20<"); expect(markup).toContain(">3<");
    for (const text of ["Открыть товар", "Проверить остаток", "/inventory", ".0000", "KZT", `>${id(1)}<`]) expect(markup).not.toContain(text);
  });

  it("tells sold out, running low and not recorded apart", async () => {
    const markup = await show(apiWith(page([item(1, "0.0000"), item(2, "2.0000"), item(3, null), item(4, "3.0000"), item(5, "5.0000", { active: false })])));
    const row = (n: number) => markup.split("<tr").find((part) => part.includes(`Кроссовки ${n}`)) ?? "";
    expect(row(1)).toContain("Нет в наличии"); expect(row(2)).toContain("Заканчивается"); expect(row(3)).toContain("Не записан");
    expect(row(3)).not.toContain("Нет в наличии"); expect(row(4)).not.toContain("Заканчивается"); expect(row(5)).toContain("Снят с продажи");
  });

  it("filters what ran out or is running low, with counts, and keeps the search", async () => {
    const api = apiWith(page([item(1, "0.0000")]));
    const markup = await show(api, { q: " air force ", status: "out", page: "2" });
    expect(Object.fromEntries(query(api))).toEqual({ q: "air force", stock: "out", limit: "51", offset: "50" });
    expect(markup).toContain('href="/products?q=air+force&amp;status=low"');
    expect(markup).toContain("Закончились"); expect(markup).toContain("Заканчиваются"); expect(markup).toContain(">192<"); expect(markup).toContain(">140<");
    expect(markup).toContain('href="/products?q=air+force&amp;status=out"'); // back to page 1
  });

  it("ignores an unknown filter", async () => {
    const api = apiWith(page([]));
    expect((await loadCatalog(api, { status: "stolen" })).status).toBe("all");
    expect(query(api).has("stock")).toBe(false);
  });

  it("pages through everything", async () => {
    const markup = await show(apiWith(page(Array.from({ length: 51 }, (_, n) => item(n + 1, "5.0000")))));
    expect(markup).toContain("Кроссовки 50"); expect(markup).not.toContain("Кроссовки 51");
    expect(markup).toContain('href="/products?page=2"');
  });

  it("shows one product when a link asks for it, with the way back to all", async () => {
    const api = apiWith(page([item(1, "4.0000")], { all: 1, low: 0, out: 0 }));
    const markup = await show(api, { product: id(1) });
    expect(query(api).get("product_id")).toBe(id(1));
    expect(markup).toContain("Показать все товары"); expect(markup).toContain('href="/products"');
    await expect(loadCatalog(apiWith(page([])), { product: "../me" })).rejects.toThrow();
  });

  it("tells an empty shop apart from a search without results", async () => {
    const none = page([], { all: 0, low: 0, out: 0 });
    expect(await show(apiWith(none))).toContain('href="/documents"');
    const search = await show(apiWith(none), { q: "zzz" });
    expect(search).toContain("Подходящих товаров нет"); expect(search).not.toContain('href="/documents"');
  });

  it("speaks Kazakh and English", async () => {
    const result = page([item(1, "0.0000")]);
    expect(await show(apiWith(result), {}, "kk")).toContain("Тауарлар мен қойма");
    expect(await show(apiWith(result), {}, "en")).toContain("Products and stock");
  });
});

describe("the old Stock address", () => {
  it("leads to the shared screen and keeps the query", () => {
    expect(stockRedirect({})).toBe("/products");
    expect(stockRedirect({ q: "air force", product: id(1) })).toBe(`/products?q=air+force&product=${id(1)}`);
    expect(stockRedirect({ q: ["a", "b"], page: undefined })).toBe("/products?q=a&q=b");
  });
});
