"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Button, Card, CardContent, CardHeader, CardTitle, Checkbox, Input, StateNotice } from "@/components/ui";
import { formatMoney } from "@/features/analytics/format";
import type { AppLocale } from "@/i18n/locales";
import type { OrderDto } from "@/services/api/reads";

/** What the product picker gets from GET /api/products: name and price only. */
export interface PickableProduct {
  readonly id: string;
  readonly name: string;
  readonly unit_price: string;
  readonly currency: string;
}

interface CreateOrderFormProps {
  /** The customer whose card this form sits on; orders are only created from a customer card. */
  readonly customerId: string;
}

type Search = { readonly state: "idle" | "searching" | "failed" } | { readonly state: "done"; readonly items: readonly PickableProduct[] };

/** "Nike Air Force 1 '07, белый, размер 42 — 67 400 ₸": name and price, never a product code. */
function pickerLabel(product: PickableProduct, locale: AppLocale): string {
  return `${product.name} — ${formatMoney(locale, Number(product.unit_price), product.currency)}`;
}

export function CreateOrderForm({ customerId }: CreateOrderFormProps) {
  const t = useTranslations("integration");
  const locale = useLocale() as AppLocale;
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<Search>({ state: "idle" });
  const [product, setProduct] = useState<PickableProduct | null>(null);
  const [quantity, setQuantity] = useState("1");
  const [reserveInventory, setReserveInventory] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [failed, setFailed] = useState<"rejected" | "unreachable" | null>(null);
  const [createdOrder, setCreatedOrder] = useState<OrderDto | null>(null);

  // Search products by name as the user types (short pause, latest answer wins).
  useEffect(() => {
    const text = query.trim();
    if (product || text.length < 2) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setSearch({ state: "searching" });
      fetch(`/api/products?${new URLSearchParams({ q: text })}`, { signal: controller.signal, cache: "no-store" })
        .then(async (response) => {
          if (!response.ok) throw new Error("search failed");
          const data = (await response.json()) as { items?: PickableProduct[] };
          setSearch({ state: "done", items: data.items ?? [] });
        })
        .catch(() => { if (!controller.signal.aborted) setSearch({ state: "failed" }); });
    }, 250);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [query, product]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || !product) return;
    setSubmitting(true);
    setFailed(null);
    setCreatedOrder(null);
    try {
      const response = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: customerId,
          items: [{ product_id: product.id, quantity: quantity.trim() }],
          reserve_inventory: reserveInventory,
        }),
      });
      if (!response.ok) {
        setFailed("rejected");
        return;
      }
      setCreatedOrder((await response.json()) as OrderDto);
    } catch {
      setFailed("unreachable");
    } finally {
      setSubmitting(false);
    }
  }

  const results = search.state === "done" ? search.items : [];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("createOrder.title")}</CardTitle>
      </CardHeader>
      <CardContent>
        <form className="page-stack" onSubmit={handleSubmit}>
          {product ? (
            <div className="page-stack">
              <strong>{pickerLabel(product, locale)}</strong>
              <Button type="button" variant="ghost" disabled={submitting} onClick={() => { setProduct(null); setSearch({ state: "idle" }); }}>{t("createOrder.change")}</Button>
            </div>
          ) : (
            <div className="page-stack">
              <Input
                id="manual-order-product"
                label={t("createOrder.productLabel")}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={t("createOrder.productPlaceholder")}
                autoComplete="off"
                maxLength={120}
                disabled={submitting}
              />
              {search.state === "searching" ? <p className="muted-copy" role="status">{t("createOrder.searching")}</p> : null}
              {search.state === "failed" ? <p className="muted-copy" role="status">{t("createOrder.searchFailed")}</p> : null}
              {search.state === "done" && !results.length ? <p className="muted-copy" role="status">{t("createOrder.noResults")}</p> : null}
              {results.length ? (
                <ul className="record-links" aria-label={t("createOrder.productLabel")}>
                  {results.map((item) => (
                    <li key={item.id}>
                      <button type="button" className="button button--ghost" onClick={() => setProduct(item)}>{pickerLabel(item, locale)}</button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          )}
          <Input
            id="manual-order-quantity"
            label={t("createOrder.quantityLabel")}
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
            inputMode="numeric"
            placeholder="1"
            required
            disabled={submitting}
          />
          <Checkbox
            id="manual-order-reserve"
            label={t("createOrder.reserveLabel")}
            description={t("createOrder.reserveDescription")}
            checked={reserveInventory}
            onChange={(event) => setReserveInventory(event.target.checked)}
            disabled={submitting}
          />
          <div className="related-actions">
            <Button
              type="submit"
              loading={submitting}
              loadingLabel={t("createOrder.submitting")}
              disabled={submitting || !product || !/^\d{1,4}$/.test(quantity.trim()) || Number(quantity) < 1}
            >
              {t("createOrder.submit")}
            </Button>
          </div>
          {failed ? (
            <StateNotice state="known-failure" title={t("createOrder.failedTitle")} description={failed === "rejected" ? t("createOrder.failedDescription") : t("createOrder.unreachable")} />
          ) : null}
          {createdOrder ? (
            <div className="page-stack">
              <StateNotice
                state={createdOrder.status === "CONFIRMED" ? "confirmed" : createdOrder.status === "NEEDS_ATTENTION" ? "waiting-human" : "pending"}
                title={t("createOrder.createdTitle")}
                description={t("createOrder.createdDescription")}
              />
              <Link className="context-link" href={`/orders/${createdOrder.id}`}>
                {t("createOrder.openOrder")}
              </Link>
            </div>
          ) : null}
        </form>
      </CardContent>
    </Card>
  );
}
