import type { CodedProblemDto, ImportColumnDto, ImportFieldDto, ImportKind, ImportMapping, ImportPreviewDto } from "@/services/api/reads";

/**
 * Pure helpers for the "What your assistant knows" page: owner-facing sentences for table rows,
 * re-mapping the preview when the owner changes a column, and turning backend codes into message keys.
 * Nothing here shows field keys or codes to the owner; they only pick which sentence to show.
 */

export type Translate = (key: string, values?: Record<string, string | number>) => string;

/** Fields per table kind, in the order the column choices are offered (used when the backend sends none). */
export const defaultFields: Record<ImportKind, readonly ImportFieldDto[]> = {
  catalog: [
    { key: "name", required: true }, { key: "color", required: false }, { key: "size", required: false },
    { key: "price", required: true }, { key: "stock", required: false }, { key: "code", required: false },
  ],
  sales: [
    { key: "date", required: true }, { key: "name", required: true }, { key: "code", required: false },
    { key: "color", required: false }, { key: "size", required: false }, { key: "quantity", required: false },
    { key: "price", required: false }, { key: "order_number", required: false }, { key: "customer", required: false },
    { key: "contact", required: false },
  ],
};

export const knownFields: Record<ImportKind, readonly string[]> = {
  catalog: defaultFields.catalog.map((field) => field.key),
  sales: defaultFields.sales.map((field) => field.key),
};

/** Narrow no-break space between thousands (67 400) and a no-break space before the currency sign. */
const thousands = " ";
const beforeCurrency = " ";

/** Reads "67 400", "67400.00", "67 400 ₸", "1,5" or "1.234,50" as a number; null when it is not one. */
export function parseAmount(raw: string): number | null {
  let value = raw.trim().replace(/[\s   ]/g, "").replace(/(₸|тг\.?|тенге|kzt)$/i, "");
  if (!value) return null;
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(value)) value = value.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(value)) value = value.replace(/,/g, "");
  else value = value.replace(",", ".");
  if (!/^-?\d+(\.\d+)?$/.test(value)) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

/** 67400 → "67 400" (narrow spaces); 1.5 → "1,5" in ru/kk and "1.5" in en. */
export function formatNumber(value: number, locale: string): string {
  const negative = value < 0;
  const [whole, fraction = ""] = Math.abs(Math.round(value * 100) / 100).toFixed(2).split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, thousands);
  const trimmed = fraction.replace(/0+$/, "");
  const decimal = locale.startsWith("en") ? "." : ",";
  return `${negative ? "-" : ""}${grouped}${trimmed ? `${decimal}${trimmed}` : ""}`;
}

/** "67400" → "67 400 ₸"; anything that is not a number is shown as the owner wrote it. */
export function formatPrice(raw: string, locale: string): string {
  const amount = parseAmount(raw);
  return amount === null ? raw.trim() : `${formatNumber(amount, locale)}${beforeCurrency}₸`;
}

function formatCount(raw: string, locale: string): string {
  const amount = parseAmount(raw);
  return amount === null ? raw.trim() : formatNumber(amount, locale);
}

/** "2025-03-12" or "2025-03-12T18:05:00" → "12 March 2025" / "12 марта 2025 г., 18:05"; other text stays as written. */
export function formatSaleDate(raw: string, locale: string): string {
  const value = raw.trim();
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(value);
  if (!match) return value;
  const [, year, month, day, hour, minute] = match;
  const date = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day), Number(hour ?? 0), Number(minute ?? 0)));
  if (!Number.isFinite(date.getTime())) return value;
  const withTime = hour !== undefined && !(hour === "00" && minute === "00");
  return date.toLocaleString(locale, { day: "numeric", month: "long", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}), timeZone: "UTC" });
}

function present(value: string | undefined): value is string { return typeof value === "string" && value.trim() !== ""; }

/**
 * One table row as a plain sentence, e.g. "Nike Air Force 1 · белые · размер 42 — 67 400 ₸ · 5 шт.".
 * The owner's own article code is not part of the sentence unless it is the only way to name the product.
 */
export function previewSentence(kind: ImportKind, values: Readonly<Record<string, string>>, t: Translate, locale: string): string {
  const { name, color, size, price, stock, code, date, quantity, order_number: order, customer, contact } = values;
  const product = present(name) ? name.trim() : kind === "sales" && present(code) ? code.trim() : "";
  if (kind === "catalog") {
    const head = [product, present(color) ? color.trim() : "", present(size) ? t("sentence.size", { size: size.trim() }) : ""].filter(Boolean).join(" · ");
    const tail = [present(price) ? formatPrice(price, locale) : "", present(stock) ? t("sentence.pieces", { count: formatCount(stock, locale) }) : ""].filter(Boolean).join(" · ");
    return [head, tail].filter(Boolean).join(" — ");
  }
  const head = [present(date) ? formatSaleDate(date, locale) : "", product, present(color) ? color.trim() : "", present(size) ? t("sentence.size", { size: size.trim() }) : ""].filter(Boolean).join(" · ");
  const amount = [present(quantity) ? t("sentence.pieces", { count: formatCount(quantity, locale) }) : "", present(price) ? formatPrice(price, locale) : ""].filter(Boolean).join(" × ");
  const who = [present(order) ? t("sentence.order", { number: order.trim() }) : "", present(customer) ? customer.trim() : "", present(contact) ? contact.trim() : ""].filter(Boolean).join(" · ");
  return [head, [amount, who].filter(Boolean).join(" · ")].filter(Boolean).join(" — ");
}

/** The mapping the backend detected: field → column index. */
export function autoMapping(columns: readonly ImportColumnDto[]): ImportMapping {
  const mapping: ImportMapping = {};
  for (const column of columns) if (column.field && mapping[column.field] === undefined) mapping[column.field] = column.index;
  return mapping;
}

export function fieldOfColumn(mapping: ImportMapping, columnIndex: number): string | null {
  return Object.entries(mapping).find(([, index]) => index === columnIndex)?.[0] ?? null;
}

/** Puts a field on a column (or clears the column with null). A field sits on one column only. */
export function assignColumn(mapping: ImportMapping, columnIndex: number, field: string | null): ImportMapping {
  const next = Object.fromEntries(Object.entries(mapping).filter(([key, index]) => index !== columnIndex && key !== field));
  if (field) next[field] = columnIndex;
  return next;
}

export function sameMapping(a: ImportMapping, b: ImportMapping): boolean {
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) => a[key] === b[key]);
}

/** Required fields with no column. In sales history the product can be named by its article instead. */
export function missingFields(kind: ImportKind, fields: readonly ImportFieldDto[], mapping: ImportMapping): string[] {
  return fields.filter((field) => field.required && mapping[field.key] === undefined)
    .filter((field) => !(kind === "sales" && field.key === "name" && mapping.code !== undefined))
    .map((field) => field.key);
}

const numericFields = new Set(["price", "stock", "quantity"]);

/** What is wrong with one re-mapped row, judged the same way the backend does for the obvious cases. */
export function rowProblem(kind: ImportKind, values: Readonly<Record<string, string>>): CodedProblemDto | null {
  if (kind === "sales" && !present(values.date)) return { code: "MISSING_DATE", params: {} };
  if (!present(values.name) && !(kind === "sales" && present(values.code))) return { code: "MISSING_NAME", params: {} };
  if (kind === "catalog" && !present(values.price)) return { code: "MISSING_PRICE", params: {} };
  for (const field of numericFields) {
    const value = values[field];
    if (present(value) && parseAmount(value) === null) return { code: "BAD_NUMBER", params: { value: value.trim() } };
  }
  return null;
}

export interface PreviewRow { readonly line: number; readonly values: Readonly<Record<string, string>>; readonly problem: CodedProblemDto | null; }

/**
 * Preview rows for the owner's current choice of columns. With the detected mapping these are the
 * backend's own rows; after a change they are rebuilt from each column's samples (samples[i] is row i).
 */
export function remapPreview(preview: ImportPreviewDto, mapping: ImportMapping): PreviewRow[] {
  if (sameMapping(mapping, autoMapping(preview.columns))) return preview.preview;
  const byIndex = new Map(preview.columns.map((column) => [column.index, column]));
  return preview.preview.map((row, position) => {
    const values: Record<string, string> = {};
    for (const [field, index] of Object.entries(mapping)) {
      const sample = byIndex.get(index)?.samples[position];
      if (sample !== undefined && sample !== "") values[field] = sample;
    }
    return { line: row.line, values, problem: rowProblem(preview.kind, values) };
  });
}

/** Row and file codes the page has wording for; anything else is worded as a general failure. */
export const problemCodes = ["MISSING_NAME", "MISSING_PRICE", "MISSING_DATE", "BAD_NUMBER", "BAD_DATE", "UNKNOWN_PRODUCT", "DUPLICATE_ROW"] as const;
export const errorCodes = [
  "EMPTY_FILE", "XLS_NOT_SUPPORTED", "UNREADABLE_FILE", "TOO_LARGE", "NO_HEADER", "MISSING_COLUMNS",
  "EMPTY_ANSWER", "EMPTY_QUESTION", "TOO_LONG", "UNSUPPORTED_FILE", "LOOKS_LIKE_TABLE",
  "WRONG_TYPE", "BAD_MAPPING", "NOT_FOUND", "OWNER_ONLY", "SESSION_ENDED", "UNAVAILABLE", "UNKNOWN",
] as const;
export type ErrorCode = (typeof errorCodes)[number];

/** Problem with one row, in plain words ("нет цены", "«abc» — не число"). */
export function describeProblem(problem: Pick<CodedProblemDto, "code" | "params">, t: Translate): string {
  if (!(problemCodes as readonly string[]).includes(problem.code)) return t("problems.OTHER");
  return t(`problems.${problem.code}`, { value: problem.params.value ?? "", line: problem.params.line ?? "" });
}

export interface PageError { readonly code: ErrorCode; readonly fields: readonly string[]; }

function codeOf(value: unknown): string | null {
  return typeof value === "string" && /^[A-Z][A-Z0-9_]*$/.test(value) ? value : null;
}

/**
 * Turns a failed BFF response into one of our codes. The backend code may come as {code} or wrapped
 * in FastAPI's {detail: {code}}; HTTP status decides when there is no code we know.
 */
export function pageError(status: number, body: unknown): PageError {
  const data = body && typeof body === "object" ? body as Record<string, unknown> : {};
  const detail = data.detail && typeof data.detail === "object" ? data.detail as Record<string, unknown> : {};
  const fieldsSource = Array.isArray(data.fields) ? data.fields : Array.isArray(detail.fields) ? detail.fields : [];
  const fields = fieldsSource.filter((field): field is string => typeof field === "string");
  for (const candidate of [codeOf(data.code), codeOf(detail.code), codeOf(data.detail)]) {
    if (candidate && (errorCodes as readonly string[]).includes(candidate)) return { code: candidate as ErrorCode, fields };
  }
  if (status === 401) return { code: "SESSION_ENDED", fields };
  if (status === 403) return { code: "OWNER_ONLY", fields };
  if (status === 413) return { code: "TOO_LARGE", fields };
  if (status === 0 || status === 404 || status >= 500) return { code: "UNAVAILABLE", fields };
  return { code: "UNKNOWN", fields };
}

/** Field name as the owner sees it ("цена"), for MISSING_COLUMNS. */
export function fieldLabel(kind: ImportKind, field: string, t: Translate): string {
  return knownFields[kind].includes(field) ? t(`fields.${kind}.${field}`) : t("fields.other");
}

export function describeError(error: PageError, kind: ImportKind | null, t: Translate): string {
  if (error.code === "MISSING_COLUMNS") {
    const names = error.fields.map((field) => (kind ? fieldLabel(kind, field, t) : field).toLocaleLowerCase()).join(", ");
    return t("errors.MISSING_COLUMNS", { fields: names || "—" });
  }
  return t(`errors.${error.code}`);
}

const almatyDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Almaty", year: "numeric", month: "2-digit", day: "2-digit" });

/** "today" / "yesterday" / a date, with the time, all in shop time (Almaty). */
export function describeWhen(iso: string, now: Date, locale: string): { readonly day: "today" | "yesterday" | "date"; readonly date: string; readonly time: string } {
  const at = new Date(iso);
  const time = at.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Almaty" });
  const day = almatyDay.format(at);
  const yesterday = almatyDay.format(new Date(now.getTime() - 86_400_000));
  if (day === almatyDay.format(now)) return { day: "today", date: "", time };
  if (day === yesterday) return { day: "yesterday", date: "", time };
  const sameYear = day.slice(0, 4) === almatyDay.format(now).slice(0, 4);
  return { day: "date", date: at.toLocaleDateString(locale, { day: "numeric", month: "long", ...(sameYear ? {} : { year: "numeric" }), timeZone: "Asia/Almaty" }), time };
}

/** Whole days between an update and now. */
export function daysSince(iso: string, now: Date): number {
  return Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 86_400_000));
}

/** Stock older than this many days gets a warning: the assistant may be quoting stock that is gone. */
export const staleStockDays = 3;

export const tableExtensions = [".xlsx", ".csv"] as const;
export const ruleExtensions = [".txt", ".md", ".docx"] as const;
export const maxUploadBytes = 25 * 1024 * 1024;

/** Checks a chosen table before sending it, with the same codes the backend uses. */
export function checkTableFile(file: { readonly name: string; readonly size: number }): ErrorCode | null {
  const name = file.name.toLowerCase();
  if (name.endsWith(".xls")) return "XLS_NOT_SUPPORTED";
  if (!tableExtensions.some((extension) => name.endsWith(extension))) return "WRONG_TYPE";
  if (file.size === 0) return "EMPTY_FILE";
  if (file.size > maxUploadBytes) return "TOO_LARGE";
  return null;
}
