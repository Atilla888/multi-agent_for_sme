import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { channelKey } from "@/components/ui";
import { parseConversationDetail, parseConversations, parseSales } from "@/services/api/reads";
import { loadAnalytics, loadConversations, type RealReadApi } from "./adapters";
import { periodPresets } from "./components";
import { RealConversationsScreen } from "./RealConversationsScreen";

const base = { customer_id: "00000000-0000-4000-8000-000000000022", customer_name: "Amina", status: "OPEN", last_message: "Hi", last_direction: "INBOUND", last_at: "2026-10-19T10:42:00Z", run_status: null, active_agent: null, outcome: null, version: 1, updated_at: "2026-10-19T10:42:00Z" };
const whatsapp = { ...base, id: "00000000-0000-4000-8000-000000000011", channel: "WHATSAPP" };
const instagram = { ...base, id: "00000000-0000-4000-8000-000000000012", channel: "INSTAGRAM", customer_name: "Dana" };

function inboxApi() {
  return {
    conversations: vi.fn().mockResolvedValue(parseConversations({ items: [whatsapp, instagram] })),
    conversation: vi.fn().mockImplementation(async (id: string) => parseConversationDetail({ conversation: id === instagram.id ? instagram : whatsapp, messages: [], runs: [] })),
  } as unknown as RealReadApi;
}

describe("channels in the inbox", () => {
  it("maps display names and API values to one channel key", () => {
    expect(channelKey("Web Chat")).toBe("WEB");
    expect(channelKey("whatsapp")).toBe("WHATSAPP");
    expect(channelKey("Fax")).toBeNull();
  });

  it("filters by channel, keeps per-channel counts and selects from the filtered list", async () => {
    const model = await loadConversations(inboxApi(), { channel: "INSTAGRAM" });
    expect(model.items.map((item) => item.channel)).toEqual(["INSTAGRAM"]);
    expect(model.channelCounts).toEqual({ WHATSAPP: 1, INSTAGRAM: 1, TELEGRAM: 0, WEB: 0 });
    expect(model.selected?.conversation.id).toBe(instagram.id);
  });

  it("ignores an unknown channel and links filters that keep the status", async () => {
    const model = await loadConversations(inboxApi(), { channel: "FAX", status: "OPEN" });
    expect(model.channel).toBe("all");
    const markup = renderToStaticMarkup(<RealConversationsScreen model={model} />);
    expect(markup).toContain('href="/conversations?status=OPEN&amp;channel=TELEGRAM"');
    expect(markup).toContain("channel-icon--instagram");
  });
});

describe("report periods", () => {
  const sales = parseSales({ series: [], target_definition: "CONFIRMED_ORDER_UNITS", included_statuses: ["CONFIRMED"], event_timestamp: "orders.created_at", cutoff: "2026-11-01T00:00:00Z", as_of: "2026-11-01T00:01:00Z", granularity: "DAY", currency_scope: "PER_CURRENCY", product_id: null });

  it("turns picked days into an inclusive range for the exclusive API end", async () => {
    const api = { sales: vi.fn().mockResolvedValue(sales) } as unknown as RealReadApi;
    const model = await loadAnalytics(api, { from: "2026-11-01", to: "2026-11-30" });
    expect(model.start).toBe("2026-11-01T00:00:00.000Z");
    expect(model.end).toBe("2026-12-01T00:00:00.000Z");
  });

  it("offers fixed quick periods ending today", () => {
    const presets = Object.fromEntries(periodPresets(new Date("2026-12-06T18:00:00Z")).map((preset) => [preset.key, [preset.from, preset.to]]));
    expect(presets.last7).toEqual(["2026-11-30", "2026-12-06"]);
    expect(presets.thisMonth).toEqual(["2026-12-01", "2026-12-06"]);
    expect(presets.lastMonth).toEqual(["2026-11-01", "2026-11-30"]);
  });
});
