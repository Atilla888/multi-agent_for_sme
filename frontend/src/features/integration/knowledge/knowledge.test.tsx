import { renderToStaticMarkup } from "react-dom/server";
import { createTranslator } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";
import { messagesFor } from "@/i18n/messages";
import { intlLocale, type AppLocale } from "@/i18n/locales";
import { withLocale } from "@/test/intl";
import { ApiError, createApiClient } from "@/services/api/client";
import { readUpload } from "@/services/api/bffErrors";
import { parseImportHistory, parseImportPreview, readApi, type ImportPreviewDto } from "@/services/api/reads";
import { AssistantKnowledgeScreen, type AssistantKnowledgeModel } from "./AssistantKnowledgeScreen";
import { presetOf, sortRules } from "./ShopRules";
import { CheckStep } from "./TableImport";
import {
  assignColumn, autoMapping, checkTableFile, describeError, describeProblem, errorCodes, formatPrice, missingFields,
  pageError, previewSentence, problemCodes, remapPreview, type Translate,
} from "./format";

function words(locale: AppLocale): Translate {
  const t = createTranslator({ locale, messages: messagesFor(locale), namespace: "documents.knows", timeZone: "Asia/Almaty" });
  return (key, values) => (t as unknown as Translate)(key, values);
}
const spaces = (text: string) => text.replace(/[\u00a0\u202f\u2009]/g, " ");
/** What the owner can read: the markup without tags and attributes. */
const visible = (markup: string) => markup.replace(/<[^>]+>/g, " ");

const preview: ImportPreviewDto = {
  kind: "catalog",
  file_name: "товары.xlsx",
  rows_total: 215,
  fields: [{ key: "name", required: true }, { key: "color", required: false }, { key: "size", required: false }, { key: "price", required: true }, { key: "stock", required: false }, { key: "code", required: false }],
  columns: [
    { index: 0, header: "Наименование", field: "name", samples: ["Nike Air Force 1", "Adidas Samba OG"] },
    { index: 1, header: "Цвет", field: "color", samples: ["белые", "чёрные"] },
    { index: 2, header: "Размер", field: "size", samples: ["42", "40"] },
    { index: 3, header: "Цена розн.", field: "price", samples: ["67 400", "59900"] },
    { index: 4, header: "Цена опт", field: null, samples: ["50 000", "45000"] },
    { index: 5, header: "Остаток", field: "stock", samples: ["5", ""] },
  ],
  missing_required: [],
  preview: [
    { line: 2, values: { name: "Nike Air Force 1", color: "белые", size: "42", price: "67400", stock: "5" }, problem: null },
    { line: 3, values: { name: "Adidas Samba OG", color: "чёрные", size: "40", price: "59900" }, problem: null },
  ],
  problems_total: 3,
};

afterEach(() => { vi.unstubAllGlobals(); });

describe("preview sentences", () => {
  it("reads a catalog row as a sentence with the price in tenge", () => {
    expect(spaces(previewSentence("catalog", preview.preview[0].values, words("ru"), intlLocale("ru")))).toBe("Nike Air Force 1 · белые · размер 42 — 67 400 ₸ · 5 шт.");
    expect(spaces(previewSentence("catalog", preview.preview[0].values, words("en"), intlLocale("en")))).toBe("Nike Air Force 1 · белые · size 42 — 67 400 ₸ · 5 pcs");
    expect(spaces(previewSentence("catalog", preview.preview[0].values, words("kk"), intlLocale("kk")))).toBe("Nike Air Force 1 · белые · 42 өлшем — 67 400 ₸ · 5 дана");
  });

  it("uses narrow no-break spaces between thousands and keeps text that is not a number", () => {
    expect(formatPrice("1234567", "ru-RU")).toBe("1\u202f234\u202f567\u00a0₸");
    expect(formatPrice("67 400 ₸", "ru-RU")).toBe("67\u202f400\u00a0₸");
    expect(formatPrice("1 299,50", "ru-RU")).toBe("1\u202f299,5\u00a0₸");
    expect(formatPrice("договорная", "ru-RU")).toBe("договорная");
  });

  it("leaves out what the row does not have and never shows the article code in a catalog row", () => {
    expect(previewSentence("catalog", { name: "Vans Old Skool", price: "39900", code: "VN-1" }, words("ru"), "ru-RU")).not.toContain("VN-1");
    expect(previewSentence("catalog", { name: "Vans Old Skool" }, words("ru"), "ru-RU")).toBe("Vans Old Skool");
  });

  it("reads a sales row with date, quantity, price and the order", () => {
    const sentence = spaces(previewSentence("sales", { date: "2025-03-12", name: "Nike Air Force 1", size: "42", quantity: "2", price: "67400", order_number: "1043", customer: "Айгерим" }, words("ru"), "ru-RU"));
    expect(sentence).toBe("12 марта 2025 г. · Nike Air Force 1 · размер 42 — 2 шт. × 67 400 ₸ · заказ 1043 · Айгерим");
  });
});

describe("changing a column", () => {
  it("keeps one field per column and rebuilds the preview from the column samples", () => {
    const mapping = assignColumn(autoMapping(preview.columns), 4, "price");
    expect(mapping.price).toBe(4);
    expect(Object.values(mapping).filter((index) => index === 3)).toHaveLength(0);
    const rows = remapPreview(preview, mapping);
    expect(spaces(previewSentence("catalog", rows[0].values, words("ru"), "ru-RU"))).toBe("Nike Air Force 1 · белые · размер 42 — 50 000 ₸ · 5 шт.");
    expect(spaces(previewSentence("catalog", rows[1].values, words("ru"), "ru-RU"))).toBe("Adidas Samba OG · чёрные · размер 40 — 45 000 ₸");
  });

  it("uses the backend's own rows while the detected mapping is kept", () => {
    expect(remapPreview(preview, autoMapping(preview.columns))).toBe(preview.preview);
  });

  it("marks rows and blocks the upload when a required column is not chosen", () => {
    const mapping = assignColumn(autoMapping(preview.columns), 3, null);
    expect(missingFields("catalog", preview.fields, mapping)).toEqual(["price"]);
    expect(remapPreview(preview, mapping)[0].problem).toEqual({ code: "MISSING_PRICE", params: {} });
    expect(missingFields("sales", [{ key: "date", required: true }, { key: "name", required: true }], { date: 0, code: 1 })).toEqual([]);
  });

  it("shows the check step in plain words, with the confirm button off while the price column is missing", () => {
    const t = words("ru");
    const markup = withLocale("ru", () => renderToStaticMarkup(<CheckStep kind="catalog" t={t} locale="ru-RU" preview={preview} mapping={assignColumn(autoMapping(preview.columns), 3, null)} busy={false} onMapping={() => undefined} onConfirm={() => undefined} onAnother={() => undefined} />));
    expect(markup).toContain("Проверьте, правильно ли мы поняли таблицу");
    expect(markup).toContain("Ваша колонка «Наименование»");
    expect(markup).toContain("Например: Nike Air Force 1, Adidas Samba OG");
    expect(markup).toContain("Не нашли колонку с ценой — выберите её выше.");
    expect(markup).toContain("нет цены");
    expect(markup).toMatch(/<button[^>]*disabled=""[^>]*><span>Всё верно, загрузить/);
    expect(markup).toContain("Выбрать другой файл");
    expect(visible(markup)).not.toMatch(/\bprice\b|\bsku\b|\bname\b/i);
  });
});

describe("error codes in plain words", () => {
  for (const locale of ["en", "ru", "kk"] as const) {
    it(`has ${locale} wording for every code in the contract`, () => {
      const t = words(locale);
      for (const code of errorCodes) {
        const text = describeError({ code, fields: ["price"] }, "catalog", t);
        expect(text, code).not.toContain(code);
        expect(text.length, code).toBeGreaterThan(5);
      }
      for (const code of problemCodes) {
        const text = describeProblem({ code, params: { value: "abc", line: "7" } }, t);
        expect(text, code).not.toContain(code);
      }
    });
  }

  it("words row problems and missing columns", () => {
    const ru = words("ru");
    expect(describeProblem({ code: "MISSING_PRICE", params: {} }, ru)).toBe("нет цены");
    expect(describeProblem({ code: "BAD_NUMBER", params: { value: "abc" } }, ru)).toBe("«abc» — не число");
    expect(describeProblem({ code: "SOMETHING_NEW", params: {} }, ru)).toBe("строку не удалось прочитать");
    expect(describeError({ code: "MISSING_COLUMNS", fields: ["price", "name"] }, "catalog", ru)).toBe("В таблице нет колонки: цена, название. Выберите её в списке выше.");
    expect(describeError({ code: "XLS_NOT_SUPPORTED", fields: [] }, "catalog", words("en"))).toContain(".xlsx");
  });

  it("finds the code in the backend body or falls back on the HTTP status", () => {
    expect(pageError(422, { code: "NO_HEADER" })).toEqual({ code: "NO_HEADER", fields: [] });
    expect(pageError(422, { code: "validation-error", detail: { code: "MISSING_COLUMNS", fields: ["price"] } })).toEqual({ code: "MISSING_COLUMNS", fields: ["price"] });
    expect(pageError(403, { code: "permission-denied" }).code).toBe("OWNER_ONLY");
    expect(pageError(404, null).code).toBe("UNAVAILABLE");
    expect(pageError(503, { code: "DEPENDENCY_UNAVAILABLE" }).code).toBe("UNAVAILABLE");
    expect(pageError(401, {}).code).toBe("SESSION_ENDED");
  });

  it("refuses old Excel and other files before sending them", () => {
    expect(checkTableFile({ name: "Остатки.XLS", size: 10 })).toBe("XLS_NOT_SUPPORTED");
    expect(checkTableFile({ name: "photo.png", size: 10 })).toBe("WRONG_TYPE");
    expect(checkTableFile({ name: "товары.xlsx", size: 26 * 1024 * 1024 })).toBe("TOO_LARGE");
    expect(checkTableFile({ name: "товары.csv", size: 10 })).toBeNull();
  });
});

const now = new Date("2026-12-10T08:00:00Z");
const model: AssistantKnowledgeModel = {
  knowledge: { products: 1089, in_stock: 898, stock_updated_at: "2026-12-10T06:38:00Z", sales: 56389, rules: 5, last_sale_at: null },
  imports: [{ kind: "catalog", file_name: "товары.xlsx", rows: 215, imported: 212, at: "2026-12-10T06:38:00Z" }],
  rules: [
    { id: "r1", question: "Доставка по городу", answer: "Курьер за 1 день, 1 500 ₸.", updated_at: null },
    { id: "r2", question: "Есть ли подарочные сертификаты?", answer: "Да, от 10 000 ₸.", updated_at: null },
  ],
};

describe("What your assistant knows page", () => {
  const forbidden = /\bSKU\b|sku,|currency=|chunk|фрагмент|\bRAG\b|embedding|Реальные данные|Real data|Live data|\bversion|верси|audience|Клиенты\/Сотрудники/i;

  it("renders in Russian with the status line, the sections and plain words only", () => {
    const markup = spaces(withLocale("ru", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={model} now={now} />)));
    expect(markup).toContain("Что знает ассистент");
    expect(markup).toMatch(/Ассистент знает:<\/strong> 1 089 товаров · 898 в наличии · 5 правил магазина · наличие обновлено сегодня в \d\d:\d\d/);
    expect(markup).toContain("Товары и наличие");
    expect(markup).toContain("Обновить таблицу");
    expect(markup).toContain("Подойдёт таблица из Excel, Google Таблиц, Kaspi или МойСклад. Колонки определим сами.");
    expect(markup).toContain('href="/templates/primer-tovary.csv"');
    expect(markup).toContain("Загружено: 1 089 товаров, 898 в наличии.");
    expect(markup).toContain('href="/products"');
    expect(markup).not.toContain("Nike Air Force 1</td>");
    expect(markup).not.toContain("Одна строка — один размер и цвет. Артикул можно не указывать.");
    expect(markup).toContain("Правила магазина");
    expect(markup).toContain("Курьер за 1 день");
    expect(markup).toContain("Есть ли подарочные сертификаты?");
    expect(markup).toContain("Не заполнено");
    expect(markup).toContain("Сохранено");
    expect(markup).toContain("Вставить из файла");
    expect(markup).toContain("+ Свой вопрос");
    expect(markup).toMatch(/<details class="card knowledge-details" id="sales">/);
    expect(markup).toContain("Нужна только для графиков продаж.");
    expect(markup).toMatch(/Сегодня \d\d:\d\d — таблица товаров «товары.xlsx», 212 из 215 строк/);
    expect(visible(markup)).not.toMatch(forbidden);
  });

  it("renders in English and Kazakh", () => {
    const en = spaces(withLocale("en", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={model} now={now} />)));
    const kk = spaces(withLocale("kk", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={model} now={now} />)));
    expect(en).toContain("What your assistant knows");
    expect(en).toMatch(/1,089 products · 898 in stock · 5 shop rules · stock updated today at \d\d:\d\d/);
    expect(en).toContain("Products and stock");
    expect(kk).toContain("Көмекші не біледі");
    expect(kk).toContain("Тауарлар және қалдықтар");
    expect(kk).toContain("Дүкен ережелері");
    expect(visible(en)).not.toMatch(forbidden);
    expect(visible(kk)).not.toMatch(forbidden);
  });

  it("warns when stock is older than three days and asks for a table when there is none", () => {
    const stale = withLocale("ru", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={{ ...model, knowledge: { ...model.knowledge!, stock_updated_at: "2026-12-05T06:00:00Z" } }} now={now} />));
    expect(stale).toContain("Наличие не обновлялось 5 дней — ассистент может ошибаться");
    expect(stale).toContain("knowledge-warning");
    const none = withLocale("ru", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={{ ...model, knowledge: { ...model.knowledge!, stock_updated_at: null } }} now={now} />));
    expect(none).toContain("Наличие ещё не загружено");
  });

  it("stays calm when the backend cannot answer yet", () => {
    const markup = withLocale("ru", () => renderToStaticMarkup(<AssistantKnowledgeScreen model={{ knowledge: null, imports: null, rules: null }} now={now} />));
    expect(markup).toContain("Сейчас не получается это проверить");
    expect(markup).toContain("Сейчас не получается загрузить правила магазина");
    expect(markup).toContain("Загрузить таблицу");
  });

  it("matches saved rules to ready cards in any language", () => {
    expect(presetOf("Delivery in the city")).toBe("cityDelivery");
    expect(presetOf("Қала ішінде жеткізу")).toBe("cityDelivery");
    expect(presetOf("Доставка по городу ")).toBe("cityDelivery");
    expect(sortRules(model.rules!).custom.map((rule) => rule.id)).toEqual(["r2"]);
  });
});

describe("API and BFF uploads", () => {
  it("sends the table as raw bytes with the file name and keeps the 422 code", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ code: "XLS_NOT_SUPPORTED" }), { status: 422, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const api = readApi(createApiClient({ baseUrl: "http://127.0.0.1:8000" }));
    const bytes = new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0xff]).buffer;
    const error = await api.previewImport("catalog", bytes, "товары.xlsx").catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).body).toEqual({ code: "XLS_NOT_SUPPORTED" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/imports/catalog/preview");
    expect(new Headers(init.headers).get("X-Filename")).toBe(encodeURIComponent("товары.xlsx"));
    expect(init.body).toBe(bytes);
  });

  it("passes the confirmed mapping and reads the import result", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ kind: "catalog", rows: 215, imported: 212, created: 200, updated: 12, skipped: [{ line: 14, code: "MISSING_PRICE", params: {} }], skipped_total: 3 }));
    vi.stubGlobal("fetch", fetchMock);
    const result = await readApi(createApiClient({ baseUrl: "http://127.0.0.1:8000" })).runImport("catalog", new ArrayBuffer(3), "a.csv", { name: 0, price: 3 });
    expect(result).toMatchObject({ imported: 212, skipped_total: 3 });
    const [url] = fetchMock.mock.calls[0] as [string];
    expect(new URL(url).searchParams.get("mapping")).toBe('{"name":0,"price":3}');
  });

  it("treats 204 from DELETE /rules/{id} as done", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(readApi(createApiClient({ baseUrl: "http://127.0.0.1:8000" })).deleteRule("r1")).resolves.toEqual({ deleted: true });
  });

  it("parses the preview and tolerates older upload history entries", () => {
    expect(parseImportPreview(preview).columns[4].field).toBeNull();
    expect(parseImportHistory({ items: [{ kind: "products", rows: 3, created: 2, updated: 1, at: "2025-03-14T12:00:00+05:00" }, { kind: "???", rows: 1, at: "x" }] }))
      .toEqual([{ kind: "catalog", file_name: null, rows: 3, imported: 3, at: "2025-03-14T12:00:00+05:00" }]);
  });

  it("BFF keeps binary bytes and decodes the file name", async () => {
    const bytes = new Uint8Array([0, 1, 2, 250, 251, 252]);
    const result = await readUpload(new Request("http://localhost/api/imports/catalog/preview", { method: "POST", body: bytes, headers: { "X-Filename": encodeURIComponent("товары.xlsx") } }));
    if (result instanceof Response) throw new Error("upload was refused");
    expect(result.fileName).toBe("товары.xlsx");
    expect(Array.from(new Uint8Array(result.body))).toEqual([0, 1, 2, 250, 251, 252]);
    const empty = await readUpload(new Request("http://localhost/x", { method: "POST", body: new Uint8Array(), headers: { "X-Filename": "a.csv" } }));
    expect(await (empty as Response).json()).toEqual({ code: "EMPTY_FILE" });
  });
});
