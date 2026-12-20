"use client";

import { useCallback } from "react";
import { useTranslations } from "next-intl";
import { encodeFileName } from "@/services/api/reads";
import { pageError, type PageError, type Translate } from "./format";

export type BffResult<T> = { readonly ok: true; readonly data: T } | { readonly ok: false; readonly error: PageError };

/** Calls this app's own /api routes; every failure comes back as one of the page's plain error codes. */
export async function callBff<T>(url: string, init?: RequestInit): Promise<BffResult<T>> {
  let response: Response;
  try {
    response = await fetch(url, { cache: "no-store", ...init });
  } catch {
    return { ok: false, error: { code: "UNAVAILABLE", fields: [] } };
  }
  const body: unknown = response.status === 204 ? null : await response.json().catch(() => null);
  return response.ok ? { ok: true, data: body as T } : { ok: false, error: pageError(response.status, body) };
}

/** A file sent as-is (binary-safe) with its name in the X-Filename header. */
export function fileUpload(file: Blob, name: string): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeFileName(name) }, body: file };
}

/** Translator for this page's messages that also accepts keys built at run time (field names, codes). */
export function useWords(): Translate {
  const t = useTranslations("documents.knows");
  return useCallback((key: string, values?: Record<string, string | number>) => (t as unknown as Translate)(key, values), [t]);
}
