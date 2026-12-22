import Link from "next/link";
import { useTranslations } from "next-intl";
import { Icon } from "@/components/ui/Icon";
import { isRouteActive, type NavItem } from "@/lib/navigation";
import { AttentionBadge } from "./Attention";

/** One sidebar row: icon, label and, for the screen where work waits for a person, a count. */
export function SidebarLink({ item, pathname }: { readonly item: NavItem; readonly pathname: string }) {
  const t = useTranslations("shell");
  const current = isRouteActive(pathname, item.href);
  const label = t(`nav.${item.key}`);
  return (
    <Link
      className={`nav-item ${current ? "nav-item--active" : ""}`.trim()}
      href={item.href}
      aria-current={current ? "page" : undefined}
      title={item.access ? t("withExtraPermission", { label }) : label}
    >
      {item.icon ? <Icon name={item.icon} size={17} /> : null}
      <span className="nav-label">{label}</span>
      {item.access ? <span className="nav-access-marker"><Icon name="lock" size={12} /><span className="sr-only">{t("needsExtraPermission")}</span></span> : null}
      {item.key === "needsReview" ? <AttentionBadge /> : null}
    </Link>
  );
}
