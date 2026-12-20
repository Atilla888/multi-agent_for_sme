import { NextRequest, NextResponse } from "next/server";
import { bffJson } from "@/services/auth/server";
import { codeError, forwardBackendErrors, readUpload } from "@/services/api/bffErrors";
import { importKinds, type ImportKind } from "@/services/api/reads";

export const runtime = "nodejs";
export const maxDuration = 130;

/** Reads the table without saving anything: detected columns and the first rows. Body: raw bytes; X-Filename: name. */
export async function POST(request: NextRequest, context: { readonly params: Promise<{ readonly kind: string }> }) {
  return bffJson(async (api) => {
    const { kind } = await context.params;
    if (!importKinds.includes(kind as ImportKind)) return codeError("UNKNOWN_KIND", 404);
    const upload = await readUpload(request);
    if (upload instanceof NextResponse) return upload;
    return forwardBackendErrors(() => api.previewImport(kind as ImportKind, upload.body, upload.fileName));
  });
}
