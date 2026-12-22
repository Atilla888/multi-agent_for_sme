import Link from "next/link";
import { useTranslations } from "next-intl";
import { avatarHue } from "@/components/ui/Avatar";
import type { AuthenticatedSession } from "@/types/auth";
import { businessLabel, initials, profileName } from "./sessionDisplay";

/** The signed-in person: initials, name and shop. Opens the profile name in Settings. */
export function ProfileLink({ session, onNavigate }: { readonly session?: AuthenticatedSession; readonly onNavigate?: () => void }) {
  const t = useTranslations("shell.account");
  if (!session) return <p className="profile-link">{t("notSignedIn")}</p>;
  const name = profileName(session);
  const roles = session.roles.map((role) => t(`roles.${role}`)).join(" / ");
  return (
    <Link className="profile-link" href="/settings#profile" title={`${name} · ${roles}`} onClick={onNavigate}>
      <span className="profile-link__avatar" aria-hidden="true">
        <span className={`avatar avatar--hue-${avatarHue(name)}`}>{initials(name)}</span>
        <span className="profile-link__online" />
      </span>
      <span className="profile-link__text">
        <strong>{name}</strong>
        <span>{businessLabel(session, t("noActiveBusiness"))}</span>
      </span>
    </Link>
  );
}
