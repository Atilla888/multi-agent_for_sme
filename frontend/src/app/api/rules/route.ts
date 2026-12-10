import { NextRequest } from "next/server";
import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors } from "@/services/api/bffErrors";
import { readRuleBody } from "@/services/api/bffRules";

export const runtime = "nodejs";

/** Shop rules: one question and the answer the assistant gives customers. */
export async function GET() {
  return bffJson(async (api) => forwardBackendErrors(async () => ({ items: await api.rules() })));
}

export async function POST(request: NextRequest) {
  return bffJson(async (api) => {
    const body = await readRuleBody(request);
    if (!("question" in body)) return body;
    return forwardBackendErrors(() => api.createRule(body.question, body.answer));
  });
}
