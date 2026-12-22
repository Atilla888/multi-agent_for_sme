import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { ApiError, createApiClient } from "./client";
import { parseAttention, parseCatalog, parseConversationDetail, parseOpenedConversation, parseOrder, readApi } from "./reads";

const id = "00000000-0000-4000-8000-000000000001";
const line = { id, product_id: id, product_name: "Nike Dunk Low", quantity: "2.0000", reserved_quantity: "0.0000", unit_price: "67400.0000", version: 1 };
const order = { id, customer_id: id, customer_name: "Нурлан", status: "NEEDS_ATTENTION", currency: "KZT", version: 3, created_at: "2026-12-20T10:14:00Z", delivery_reference: null, items: [line] };

const fakeApi = vi.hoisted(() => ({ attention: vi.fn(), confirmOrder: vi.fn(), cancelOrder: vi.fn(), openConversation: vi.fn() }));
vi.mock("@/services/auth/server", async () => {
  const { NextResponse } = await import("next/server");
  return {
    bffJson: async (run: (api: unknown) => Promise<unknown>) => {
      const result = await run(fakeApi);
      return result instanceof NextResponse ? result : NextResponse.json(result);
    },
  };
});
beforeEach(() => { vi.clearAllMocks(); });

const post = (body: unknown) => new NextRequest("http://127.0.0.1:3000/api/x", { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) });
const context = (value: string) => ({ params: Promise.resolve({ id: value }) });

describe("reading orders that need a person", () => {
  it("reads the channel, its connection, the conversation and the stock of every line", () => {
    const parsed = parseOrder({ ...order, status: "CANCELLED", channel: "TELEGRAM", channel_connected: false, conversation_id: id, items: [{ ...line, available_quantity: "1.0000" }, { ...line, available_quantity: null }] });
    expect(parsed).toMatchObject({ status: "CANCELLED", channel: "TELEGRAM", channel_connected: false, conversation_id: id });
    expect(parsed.items.map((item) => item.available_quantity)).toEqual(["1.0000", null]);
  });

  it("does not guess a connection or a stock the server did not give", () => {
    const parsed = parseOrder(order);
    expect(parsed).toMatchObject({ channel: null, channel_connected: null, conversation_id: null });
    expect(parsed.items[0].available_quantity).toBeNull();
    expect(() => parseOrder({ ...order, channel_connected: "yes" })).toThrow();
    expect(() => parseOrder({ ...order, items: [{ ...line, available_quantity: 5 }] })).toThrow();
  });

  it("reads the attention counts, the catalogue and an opened conversation strictly", () => {
    expect(parseAttention({ conversations: 2, orders: 760, total: 762 })).toEqual({ conversations: 2, orders: 760, total: 762 });
    expect(() => parseAttention({ conversations: 2, orders: -1, total: 1 })).toThrow();
    const item = { id, name: "Nike Dunk Low", unit_price: "67400.0000", currency: "KZT", active: true, available_quantity: null, reserved_quantity: null, observed_at: null };
    const catalog = parseCatalog({ items: [item], counts: { all: 1, low: 0, out: 0 }, low_stock_max: 2 });
    expect(catalog.items[0].available_quantity).toBeNull(); expect(catalog.low_stock_max).toBe(2);
    expect(() => parseCatalog({ items: [{ ...item, active: "yes" }], counts: { all: 1, low: 0, out: 0 }, low_stock_max: 2 })).toThrow();
    expect(parseOpenedConversation({ id, customer_id: id, channel: "TELEGRAM", status: "OPEN", created: true }).id).toBe(id);
  });

  it("reads whether the chat's messenger is connected, and leaves it open when unknown", () => {
    const conversation = { id, customer_id: id, customer_name: null, channel: "TELEGRAM", status: "OPEN", last_message: null, last_direction: null, last_at: null, run_status: null, active_agent: null, outcome: null, version: 1, updated_at: "2026-12-20T10:14:00Z" };
    expect(parseConversationDetail({ conversation, messages: [], runs: [], channel_connected: false }).channel_connected).toBe(false);
    expect(parseConversationDetail({ conversation, messages: [], runs: [] }).channel_connected).toBeNull();
  });

  it("sends the version the person saw", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(order)));
    vi.stubGlobal("fetch", fetchMock);
    const api = readApi(createApiClient({ baseUrl: "http://127.0.0.1:8105" }));
    await api.confirmOrder(id, 3);
    await api.cancelOrder(id, 3);
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([url]) => url)).toEqual([`http://127.0.0.1:8105/orders/${id}/confirm`, `http://127.0.0.1:8105/orders/${id}/cancel`]);
    for (const [, init] of calls) { expect(init.method).toBe("POST"); expect(init.body).toBe('{"version":3}'); }
    vi.unstubAllGlobals();
  });
});

describe("browser routes for orders", () => {
  it("gives the menu one count of everything that waits", async () => {
    fakeApi.attention.mockResolvedValue({ conversations: 1, orders: 2, total: 3 });
    const { GET } = await import("@/app/api/attention/route");
    expect(await (await GET()).json()).toEqual({ conversations: 1, orders: 2, total: 3 });
  });

  it.each(["confirm", "cancel"] as const)("%s needs a real order and the version that was on screen", async (action) => {
    const { POST } = action === "confirm" ? await import("@/app/api/orders/[id]/confirm/route") : await import("@/app/api/orders/[id]/cancel/route");
    const write = action === "confirm" ? fakeApi.confirmOrder : fakeApi.cancelOrder;
    expect((await POST(post({ version: 3 }), context("..%2Fbusiness"))).status).toBe(404);
    for (const body of [{}, { version: "3" }, { version: 0 }, { version: 1.5 }, "not json"]) expect((await POST(post(body), context(id))).status).toBe(422);
    expect(write).not.toHaveBeenCalled();
    write.mockResolvedValue(order);
    expect((await POST(post({ version: 3 }), context(id))).status).toBe(200);
    expect(write).toHaveBeenCalledWith(id, 3);
  });

  it("passes on why the server refused", async () => {
    const { POST } = await import("@/app/api/orders/[id]/confirm/route");
    fakeApi.confirmOrder.mockRejectedValue(new ApiError("failed", 409, null, { code: "INSUFFICIENT_INVENTORY", message: "Not enough stock" }));
    const response = await POST(post({ version: 3 }), context(id));
    expect(response.status).toBe(409);
    expect(await response.json()).toMatchObject({ code: "INSUFFICIENT_INVENTORY" });
  });

  it("opens the customer's conversation", async () => {
    const { POST } = await import("@/app/api/customers/[id]/conversation/route");
    expect((await POST(post({}), context("abc"))).status).toBe(404);
    fakeApi.openConversation.mockResolvedValue({ id, customer_id: id, channel: "TELEGRAM", status: "OPEN", created: false });
    expect(await (await POST(post({}), context(id))).json()).toMatchObject({ id });
    expect(fakeApi.openConversation).toHaveBeenCalledWith(id);
  });
});
