import { NextRequest, NextResponse } from "next/server";
import { bffJson } from "@/services/auth/server";
import { forwardBackendErrors, readUpload } from "@/services/api/bffErrors";

export const runtime = "nodejs";
export const maxDuration = 130;

/** Plain text from a .txt/.md/.docx file, for the owner to check and save as an answer. Nothing is saved here. */
export async function POST(request: NextRequest) {
  return bffJson(async (api) => {
    const upload = await readUpload(request);
    if (upload instanceof NextResponse) return upload;
    return forwardBackendErrors(async () => ({ text: await api.extractRuleText(upload.body, upload.fileName) }));
  });
}
