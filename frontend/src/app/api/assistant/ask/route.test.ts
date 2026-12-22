import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/services/api/client";

const askAssistant = vi.hoisted(() => vi.fn());
vi.mock("@/services/auth/server", async () => {
  const { NextResponse } = await import("next/server");
  return {
    bffJson: async (run: (api: unknown) => Promise<unknown>) => {
      const result = await run({ askAssistant });
      return result instanceof NextResponse ? result : NextResponse.json(result);
    },
  };
});

import { POST } from "./route";

const thread = "e2133f11-27e0-51b9-9025-b72e1742633a";
const post = (body: unknown) => POST(new NextRequest("http://127.0.0.1:3000/api/assistant/ask", { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) }));

describe("POST /api/assistant/ask", () => {
  beforeEach(() => { askAssistant.mockReset().mockResolvedValue({ answer: "ok" }); });

  it("passes on only the question, the address, the language and the thread", async () => {
    const response = await post({ question: " Что важно? ", path: "/orders?status=CREATED", locale: "kk", thread_id: thread, revenue: 5, business_id: "x" });
    expect(response.status).toBe(200);
    expect(askAssistant).toHaveBeenCalledWith({ question: "Что важно?", path: "/orders?status=CREATED", locale: "kk", thread_id: thread });
  });

  it("replaces odd values with safe ones", async () => {
    await post({ question: "?", path: "https://evil.example", locale: "xx", thread_id: "1" });
    expect(askAssistant).toHaveBeenCalledWith({ question: "?", path: "/", locale: "ru" });
  });

  it("stops an empty, long or broken question", async () => {
    for (const body of [{ question: "  " }, { question: "x".repeat(1001) }, {}, "not json"]) expect((await post(body)).status).toBe(422);
    expect(askAssistant).not.toHaveBeenCalled();
  });

  it("keeps the backend's refusal", async () => {
    askAssistant.mockRejectedValue(new ApiError("Forbidden", 403, null, { code: "FORBIDDEN", message: "Owner role is required" }));
    expect((await post({ question: "?" })).status).toBe(403);
  });
});
