import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { channelKey } from "@/components/ui";
import { parseConversationDetail, parseConversations } from "@/services/api/reads";
import { loadConversations, type RealReadApi } from "./adapters";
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
