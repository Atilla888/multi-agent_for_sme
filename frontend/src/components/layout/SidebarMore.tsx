"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { Preferences } from "./Preferences";

/** “More”: a small panel with the language and theme. Closes on Escape or a click elsewhere. */
export function SidebarMore() {
  const t = useTranslations("shell");
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div className="sidebar-more" ref={root}>
      <button ref={button} className="nav-item" type="button" aria-expanded={open} aria-controls={id} title={t("moreHint")} onClick={() => setOpen((value) => !value)}>
        <Icon name="more" size={17} strokeWidth={3} />
        <span className="nav-label">{t("more")}</span>
      </button>
      <div className="sidebar-more__panel" id={id} hidden={!open}>
        <Preferences className="preferences--panel" />
      </div>
    </div>
  );
}
