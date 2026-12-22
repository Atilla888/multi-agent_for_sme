import type { assistant } from "@/i18n/messages/assistant";
import type { AssistantAnswerDto, AssistantLinkDto } from "@/services/api/reads";

/** Translation key under assistant.screens; the server works its own screen out from the address. */
export type ScreenKey = keyof typeof assistant.en.screens;

const lists: Readonly<Record<string, ScreenKey>> = {
  overview: "home", conversations: "conversations", escalations: "needs_attention",
  products: "products", inventory: "products", orders: "orders", customers: "customers",
  documents: "documents", integrations: "channels", analytics: "reports", forecasts: "reports", settings: "settings",
};
const records: Readonly<Record<string, ScreenKey>> = { orders: "order", customers: "customer", conversations: "conversation" };

/** The screen an address belongs to, for the panel's words and example questions. */
export function screenOf(path: string): ScreenKey {
  const [first = "", second] = path.split(/[?#]/, 1)[0].split("/").filter(Boolean);
  return (second ? records[first] : undefined) ?? lists[first] ?? "other";
}

const screenHrefs: Readonly<Record<AssistantLinkDto["target"], string>> = {
  home: "/overview", conversations: "/conversations", needs_attention: "/escalations",
  products: "/products", products_low: "/products?status=low", products_out: "/products?status=out",
  orders: "/orders", orders_waiting: "/orders?status=NEEDS_ATTENTION", customers: "/customers",
  documents: "/documents", channels: "/integrations", reports: "/analytics", settings: "/settings",
  order: "/orders", customer: "/customers", conversation: "/conversations",
};

export function linkHref({ target, id }: AssistantLinkDto): string {
  return id ? `${screenHrefs[target]}/${id}` : screenHrefs[target];
}

/** Keeps "11 500 000 ₸" on one line. */
export function keepNumbersWhole(text: string): string {
  return text.replace(/(\d)[ \u00a0](?=\d{3}(?!\d))/g, "$1\u202f").replace(/(\d)[ \u00a0](?=[₸$€₽%])/g, "$1\u00a0");
}

export type AskFailure = "forbidden" | "signedOut" | "unavailable";
export interface Question { readonly question: string; readonly path: string; readonly locale: string; readonly threadId: string | null }

/** One question to the server. It gets the address only; every figure in the answer is read there. */
export async function ask({ question, path, locale, threadId }: Question, signal?: AbortSignal): Promise<AssistantAnswerDto | AskFailure> {
  try {
    const response = await fetch("/api/assistant/ask", {
      method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store", signal,
      body: JSON.stringify({ question, path, locale, ...(threadId ? { thread_id: threadId } : {}) }),
    });
    if (response.ok) return (await response.json()) as AssistantAnswerDto;
    return response.status === 403 ? "forbidden" : response.status === 401 ? "signedOut" : "unavailable";
  } catch {
    return "unavailable";
  }
}

export interface Turn {
  readonly id: number;
  readonly question: string;
  /** The address the question was asked on; a retry asks about the same one. */
  readonly path: string;
  readonly answer?: AssistantAnswerDto;
  readonly failure?: AskFailure;
}
