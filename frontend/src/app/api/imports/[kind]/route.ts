import { NextRequest, NextResponse } from "next/server";
import { bffJson } from "@/services/auth/server";
import { codeError, forwardBackendErrors, readUpload } from "@/services/api/bffErrors";
import { importKinds, type ImportKind, type ImportMapping } from "@/services/api/reads";

export const runtime = "nodejs";
export const maxDuration = 130;

/** Only {"field": columnIndex} with sane keys and indexes is passed on. */
function parseMapping(raw: string | null): ImportMapping | null | undefined {
  if (raw === null) return undefined;
  try {
    const value: unknown = JSON.parse(raw);
    if (!value || typeof value !== "object" || Array.isArray(value)) return null;
    const entries = Object.entries(value as Record<string, unknown>);
    if (entries.length > 40) return null;
    for (const [key, index] of entries) {
      if (!/^[a-z][a-z0-9_]{0,40}$/.test(key) || typeof index !== "number" || !Number.isSafeInteger(index) || index < 0 || index > 10_000) return null;
    }
    return Object.fromEntries(entries) as ImportMapping;
  } catch {
    return null;
  }
}

/** Imports the table with the owner's confirmed column mapping. Body: the file's raw bytes; X-Filename: its name. */
export async function POST(request: NextRequest, context: { readonly params: Promise<{ readonly kind: string }> }) {
  return bffJson(async (api) => {
    const { kind } = await context.params;
    if (!importKinds.includes(kind as ImportKind)) return codeError("UNKNOWN_KIND", 404);
    const mapping = parseMapping(request.nextUrl.searchParams.get("mapping"));
    if (mapping === null) return codeError("BAD_MAPPING");
    const upload = await readUpload(request);
    if (upload instanceof NextResponse) return upload;
    return forwardBackendErrors(() => api.runImport(kind as ImportKind, upload.body, upload.fileName, mapping));
  });
}
