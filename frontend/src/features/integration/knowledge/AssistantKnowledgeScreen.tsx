"use client";

import { useState } from "react";
import { useLocale } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, StateNotice, Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { intlLocale, type AppLocale } from "@/i18n/locales";
import type { AssistantKnowledgeDto, ImportHistoryDto, ShopRuleDto } from "@/services/api/reads";
import { callBff, useWords } from "./client";
import { daysSince, describeWhen, formatPrice, staleStockDays, type Translate } from "./format";
import { ShopRules } from "./ShopRules";
import { TableImport } from "./TableImport";

/** What the page starts with; a part the backend could not give is null and gets a calm notice. */
export interface AssistantKnowledgeModel {
  readonly knowledge: AssistantKnowledgeDto | null;
  readonly imports: readonly ImportHistoryDto[] | null;
  readonly rules: readonly ShopRuleDto[] | null;
}

export const exampleFiles = { catalog: "/templates/primer-tovary.csv", sales: "/templates/primer-prodazhi.csv" } as const;

function when(t: Translate, iso: string, now: Date, locale: string, group: "status.when" | "history.when"): string {
  const moment = describeWhen(iso, now, locale);
  return t(`${group}.${moment.day}`, { date: moment.date, time: moment.time });
}

/** The owner's page: what the assistant knows, and the three things they can give it. */
export function AssistantKnowledgeScreen({ model, now: fixedNow }: { readonly model: AssistantKnowledgeModel; readonly now?: Date }) {
  const t = useWords();
  const [now] = useState(() => fixedNow ?? new Date());
  const [knowledge, setKnowledge] = useState(model.knowledge);
  const [imports, setImports] = useState(model.imports);

  async function refresh() {
    const [status, history] = await Promise.all([
      callBff<AssistantKnowledgeDto>("/api/assistant/knowledge"),
      callBff<{ items: ImportHistoryDto[] }>("/api/imports"),
    ]);
    if (status.ok) setKnowledge(status.data);
    if (history.ok && Array.isArray(history.data?.items)) setImports(history.data.items);
  }

  const hasCatalog = (knowledge?.products ?? 0) > 0 || (imports ?? []).some((item) => item.kind === "catalog");
  const hasSales = (knowledge?.sales ?? 0) > 0 || (imports ?? []).some((item) => item.kind === "sales");

  return <div className="feature-page business-screen knowledge-screen">
    <PageHeader title={t("title")} description={t("description")} />
    <KnowledgeStatus knowledge={knowledge} now={now} />

    <Card aria-labelledby="knowledge-catalog-title">
      <CardHeader>
        <div>
          <CardTitle id="knowledge-catalog-title">{t("catalog.title")}</CardTitle>
          <CardDescription>{t("catalog.description")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <TableImport kind="catalog" hasData={hasCatalog} exampleHref={exampleFiles.catalog} example={hasCatalog ? <CatalogLoaded products={knowledge?.products ?? 0} inStock={knowledge?.in_stock ?? 0} /> : <CatalogExample />} onImported={() => void refresh()} />
      </CardContent>
    </Card>

    <Card id="rules" aria-labelledby="knowledge-rules-title">
      <CardHeader>
        <div>
          <CardTitle id="knowledge-rules-title">{t("rules.title")}</CardTitle>
          <CardDescription>{t("rules.description")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {model.rules ? <ShopRules initial={model.rules} onChanged={() => void refresh()} />
          : <StateNotice state="dependency-unavailable" title={t("rules.unavailable.title")} description={t("rules.unavailable.description")} />}
      </CardContent>
    </Card>

    <details className="card knowledge-details" id="sales">
      <summary>
        <span className="card__title">{t("sales.title")}</span>
        <span className="card__description">{t("sales.description")}</span>
      </summary>
      <TableImport kind="sales" hasData={hasSales} exampleHref={exampleFiles.sales} onImported={() => void refresh()} />
    </details>

    <UploadHistory items={imports} now={now} />
  </div>;
}

/** «Ассистент знает: 1 089 товаров · 898 в наличии · 5 правил магазина · наличие обновлено сегодня в 11:38». */
export function KnowledgeStatus({ knowledge, now }: { readonly knowledge: AssistantKnowledgeDto | null; readonly now: Date }) {
  const t = useWords();
  const locale = intlLocale(useLocale() as AppLocale);
  if (!knowledge) return <StateNotice state="dependency-unavailable" title={t("status.unavailable.title")} description={t("status.unavailable.description")} />;
  const updated = knowledge.stock_updated_at;
  const parts = [
    t("status.products", { count: knowledge.products }),
    updated ? t("status.inStock", { count: knowledge.in_stock }) : "",
    t("status.rules", { count: knowledge.rules }),
    updated ? t("status.stockUpdated", { when: when(t, updated, now, locale, "status.when") }) : "",
  ].filter(Boolean);
  const days = updated ? daysSince(updated, now) : 0;
  return <section className="knowledge-status" aria-label={t("status.label")}>
    <p className="knowledge-status__line"><strong>{t("status.label")}:</strong> {parts.join(" · ")}</p>
    {knowledge.products === 0 ? <StateNotice state="not-configured" title={t("status.noProducts.title")} description={t("status.noProducts.description")} />
      : !updated ? <StateNotice state="not-configured" title={t("status.noStock.title")} description={t("status.noStock.description")} />
        : days > staleStockDays ? <StateNotice className="knowledge-warning" state="stale-conflict" title={t("status.stale.title", { days })} description={t("status.stale.description")} />
          : null}
  </section>;
}

const exampleRows = [
  { name: "Nike Air Force 1", color: "white", size: "41", price: "67400", stock: "3", code: "AF1-W-41" },
  { name: "Nike Air Force 1", color: "white", size: "42", price: "67400", stock: "5", code: "" },
  { name: "Adidas Samba OG", color: "black", size: "40", price: "59900", stock: "0", code: "" },
] as const;

/** Once a table is in, the example would look like the shop's own data: point to the real lists instead. */
function CatalogLoaded({ products, inStock }: { products: number; inStock: number }) {
  const t = useWords();
  const n = new Intl.NumberFormat(intlLocale(useLocale() as AppLocale));
  return <div className="knowledge-loaded">
    <p>{t("catalog.loaded", { count: n.format(products), inStock: n.format(inStock) })}</p>
    <p><a className="context-link" href="/products">{t("catalog.viewProducts")}</a> · <a className="context-link" href="/inventory">{t("catalog.viewStock")}</a></p>
  </div>;
}

/** A three-row picture of the expected table, with the same columns as the downloadable example. */
export function CatalogExample() {
  const t = useWords();
  const locale = intlLocale(useLocale() as AppLocale);
  const columns = ["name", "color", "size", "price", "stock", "code"] as const;
  const numericColumns = new Set<string>(["size", "price", "stock"]);
  return <Table scrollLabel={t("catalog.exampleCaption")} className="knowledge-example">
    <TableCaption>{t("catalog.exampleCaption")}</TableCaption>
    <TableHeader><TableRow>{columns.map((column) => <TableHead key={column} className={numericColumns.has(column) ? "cell-number" : undefined}>{t(`fields.catalog.${column}`)}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{exampleRows.map((row, index) => <TableRow key={index}>
      <TableCell>{row.name}</TableCell>
      <TableCell>{t(`example.${row.color}`)}</TableCell>
      <TableCell className="cell-number">{row.size}</TableCell>
      <TableCell className="cell-number">{formatPrice(row.price, locale).replace(/ ₸$/, "")}</TableCell>
      <TableCell className="cell-number">{row.stock}</TableCell>
      <TableCell>{row.code}</TableCell>
    </TableRow>)}</TableBody>
  </Table>;
}

/** «Сегодня 11:38 — таблица товаров «товары.xlsx», 212 из 215 строк». */
export function UploadHistory({ items, now }: { readonly items: readonly ImportHistoryDto[] | null; readonly now: Date }) {
  const t = useWords();
  const locale = intlLocale(useLocale() as AppLocale);
  if (items === null) return null;
  return <section className="knowledge-history" aria-labelledby="knowledge-history-title">
    <h2 id="knowledge-history-title">{t("history.title")}</h2>
    {items.length === 0 ? <p className="muted-copy">{t("history.empty")}</p> : <ul>
      {items.slice(0, 10).map((item, index) => {
        const values = { when: when(t, item.at, now, locale, "history.when"), what: t(`history.kinds.${item.kind}`), imported: item.imported, rows: item.rows };
        return <li key={`${item.at}-${index}`}>{item.file_name ? t("history.item", { ...values, file: item.file_name }) : t("history.itemNoFile", values)}</li>;
      })}
    </ul>}
  </section>;
}

/** Shown instead of the page to anyone who is not the shop owner. */
export function AssistantKnowledgeOwnerOnly() {
  const t = useWords();
  return <div className="feature-page business-screen knowledge-screen">
    <PageHeader title={t("title")} />
    <StateNotice state="permission-denied" title={t("ownerOnly.title")} description={t("ownerOnly.description")} />
  </div>;
}
