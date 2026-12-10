import { NextRequest } from "next/server";
import { bffJson } from "@/services/auth/server";
import { codeError, forwardBackendErrors } from "@/services/api/bffErrors";
import { readRuleBody } from "@/services/api/bffRules";

export const runtime = "nodejs";

const idPattern = /^[A-Za-z0-9_-]{1,100}$/;

export async function PUT(request: NextRequest, context: { readonly params: Promise<{ readonly id: string }> }) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!idPattern.test(id)) return codeError("NOT_FOUND", 404);
    const body = await readRuleBody(request);
    if (!("question" in body)) return body;
    return forwardBackendErrors(() => api.updateRule(id, body.question, body.answer));
  });
}

export async function DELETE(_request: NextRequest, context: { readonly params: Promise<{ readonly id: string }> }) {
  return bffJson(async (api) => {
    const { id } = await context.params;
    if (!idPattern.test(id)) return codeError("NOT_FOUND", 404);
    return forwardBackendErrors(() => api.deleteRule(id));
  });
}
