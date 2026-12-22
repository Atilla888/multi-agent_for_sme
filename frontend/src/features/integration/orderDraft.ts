import type { useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/locales";
import type { OrderDto } from "@/services/api/reads";
import { formatDay } from "./format";
import { awaitsDecision, shortLines } from "./orderStock";

/** First words to the customer about an order. Staff edit and send them; nothing is sent by itself. */
export function orderDraft(t: ReturnType<typeof useTranslations<"integration">>, locale: AppLocale, order: OrderDto): string {
  const date = formatDay(locale, order.created_at);
  const greeting = order.delivery_reference ? t("order.draft.greetingNumber", { number: order.delivery_reference, date }) : t("order.draft.greeting", { date });
  if (!awaitsDecision(order)) return greeting;
  const missing = shortLines(order).slice(0, 5).map((item) => item.product_name ?? t("order.unknownProduct"));
  return `${greeting} ${missing.length ? t("order.draft.short", { products: missing.join("; ") }) : t("order.draft.ready")}`;
}
