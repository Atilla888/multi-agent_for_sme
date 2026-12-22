"use client";

import { useTranslations } from "next-intl";
import { Icon } from "@/components/ui/Icon";
import { launcherId, useAssistant } from "./AssistantProvider";

/** Opens the owner's chat. It sits in the top bar, so it never covers a tab bar or a message field. */
export function AssistantLauncher() {
  const t = useTranslations("assistant");
  const { available, open, setOpen } = useAssistant();
  if (!available) return null;
  return (
    <button id={launcherId} className="assistant-launcher" type="button" aria-expanded={open} aria-controls="assistant-panel" title={t("openHint")} onClick={() => setOpen(!open)}>
      <Icon name="message" size={16} />
      <span>{t("open")}</span>
    </button>
  );
}
