"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { Button, Card, CardContent, CardHeader, CardTitle, Checkbox, Input, Select, StateNotice } from "@/components/ui";
import type { OrderDto, ProductDto } from "@/services/api/reads";

interface CreateOrderFormProps {
  readonly customerId?: string;
  readonly products: readonly ProductDto[];
}

export function CreateOrderForm({ customerId: fixedCustomerId, products }: CreateOrderFormProps) {
  const t = useTranslations("integration");
  const [customerId, setCustomerId] = useState(fixedCustomerId ?? "");
  const [productId, setProductId] = useState(products[0]?.id ?? "");
  const [quantity, setQuantity] = useState("1");
  const [reserveInventory, setReserveInventory] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [createdOrder, setCreatedOrder] = useState<OrderDto | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setErrorMessage(null);
    setCreatedOrder(null);
    try {
      const response = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: (fixedCustomerId ?? customerId).trim(),
          items: [{ product_id: productId.trim(), quantity: quantity.trim() }],
          reserve_inventory: reserveInventory,
        }),
      });
      if (!response.ok) {
        const data = (await response.json().catch(() => null)) as { message?: string } | null;
        setErrorMessage(data?.message ?? t("createOrder.failedStatus", { status: String(response.status) }));
        return;
      }
      const order = (await response.json()) as OrderDto;
      setCreatedOrder(order);
    } catch {
      setErrorMessage(t("createOrder.unreachable"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("createOrder.title")}</CardTitle>
      </CardHeader>
      <CardContent>
        <form className="page-stack" onSubmit={handleSubmit}>
          {!fixedCustomerId ? (
            <Input
              id="manual-order-customer-id"
              label={t("createOrder.customerIdLabel")}
              value={customerId}
              onChange={(event) => setCustomerId(event.target.value)}
              placeholder={t("createOrder.customerIdPlaceholder")}
              required
              disabled={submitting}
            />
          ) : null}
          {products.length > 0 ? (
            <Select
              id="manual-order-product"
              label={t("createOrder.productLabel")}
              value={productId}
              onChange={(event) => setProductId(event.target.value)}
              required
              disabled={submitting}
            >
              {products.map((product) => (
                <option key={product.id} value={product.id}>
                  {product.name} ({product.sku}) — {product.unit_price} {product.currency}
                </option>
              ))}
            </Select>
          ) : (
            <Input
              id="manual-order-product-id"
              label={t("createOrder.productIdLabel")}
              value={productId}
              onChange={(event) => setProductId(event.target.value)}
              placeholder={t("createOrder.productIdPlaceholder")}
              required
              disabled={submitting}
            />
          )}
          <Input
            id="manual-order-quantity"
            label={t("createOrder.quantityLabel")}
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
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
              disabled={submitting || !(fixedCustomerId ?? customerId).trim() || !productId.trim() || !quantity.trim()}
            >
              {t("createOrder.submit")}
            </Button>
          </div>
          {errorMessage ? (
            <StateNotice state="known-failure" title={t("createOrder.failedTitle")} description={errorMessage} />
          ) : null}
          {createdOrder ? (
            <div className="page-stack">
              <StateNotice
                state={createdOrder.status === "CONFIRMED" ? "confirmed" : createdOrder.status === "NEEDS_ATTENTION" ? "waiting-human" : "pending"}
                title={t("createOrder.createdTitle", { status: createdOrder.status })}
                description={t("createOrder.createdDescription")}
              />
              <Link className="context-link" href={`/orders/${createdOrder.id}`}>
                {t("createOrder.openOrder", { id: createdOrder.id })}
              </Link>
            </div>
          ) : null}
        </form>
      </CardContent>
    </Card>
  );
}
