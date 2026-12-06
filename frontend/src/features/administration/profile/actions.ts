"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { ApiError } from "@/services/api/client";
import { authenticatedWriteApi } from "@/services/auth/server";
import { localPreviewEnabled } from "@/services/auth/localPreview";
import { profileOutcome, validBusinessName } from "./model";

/** Saves the business name, then reloads the whole workspace so the sidebar shows it too. */
export async function renameBusinessAction(formData: FormData): Promise<void> {
  if (localPreviewEnabled()) redirect("/settings?profile=preview");
  const name = validBusinessName(String(formData.get("name") ?? ""));
  const version = Number(formData.get("version"));
  if (!name || !Number.isSafeInteger(version) || version < 1) redirect("/settings?profile=invalid");
  let outcome: string = "saved";
  try {
    await (await authenticatedWriteApi()).renameBusiness(name, version);
  } catch (error) {
    if (!(error instanceof ApiError)) throw error; // Keeps Next.js redirect signals.
    outcome = profileOutcome(error.status);
  }
  revalidatePath("/", "layout");
  redirect(`/settings?profile=${outcome}`);
}
