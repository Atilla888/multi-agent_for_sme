import { NextResponse } from "next/server";
import { ApiError } from "./client";

const noStore = { "Cache-Control": "no-store" };

export function validationError(message: string) {
  return NextResponse.json({ code: "VALIDATION_ERROR", message }, { status: 422, headers: noStore });
}

/**
 * Pass the backend's own 4xx body (its plain-language message, or an import report with row errors)
 * through to the browser. 401 and everything else fall through to bffJson's generic handling.
 */
export async function forwardBackendErrors(run: () => Promise<unknown>): Promise<unknown> {
  try {
    return await run();
  } catch (error) {
    if (error instanceof ApiError && error.status >= 402 && error.status < 500 && error.body && typeof error.body === "object" && !Array.isArray(error.body)) {
      return NextResponse.json({ code: error.kind, requestId: error.requestId, ...(error.body as Record<string, unknown>) }, { status: error.status, headers: noStore });
    }
    throw error;
  }
}

/** A plain error code the page words itself (same shape as the backend's coded errors). */
export function codeError(code: string, status = 422) {
  return NextResponse.json({ code }, { status, headers: noStore });
}

/** Upload limit shared by tables and rule files; the backend applies the same one. */
export const maxUploadBytes = 25 * 1024 * 1024;

/**
 * Reads an upload exactly as the browser sent it (binary-safe, so .xlsx and .docx survive) and the
 * original file name from the URL-encoded X-Filename header. Returns a coded error response instead
 * when the body is empty, too large, or has no usable name.
 */
export async function readUpload(request: Request): Promise<{ readonly body: ArrayBuffer; readonly fileName: string } | NextResponse> {
  const declared = Number(request.headers.get("content-length") ?? "0");
  if (declared > maxUploadBytes) return codeError("TOO_LARGE");
  let fileName = "";
  try { fileName = decodeURIComponent(request.headers.get("x-filename") ?? "").trim(); } catch { fileName = ""; }
  if (!fileName || fileName.length > 255 || /[\u0000-\u001f/\\]/.test(fileName)) return codeError("UNREADABLE_FILE");
  const body = await request.arrayBuffer();
  if (body.byteLength === 0) return codeError("EMPTY_FILE");
  if (body.byteLength > maxUploadBytes) return codeError("TOO_LARGE");
  return { body, fileName };
}
