import { useTranslations } from "next-intl";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, StateNotice } from "@/components/ui";
import { renameBusinessAction } from "./actions";
import type { BusinessProfileModel } from "./model";

/** The one setting an owner can already change: the business name shown across the workspace. */
export function BusinessProfileCard({ model }: { readonly model: BusinessProfileModel }) {
  const t = useTranslations("administration.settings.profile");
  const { profile, canEdit, message } = model;
  const notice = message === "saved"
    ? <StateNotice state="success" title={t("saved")} />
    : message ? <StateNotice state={message === "stale" ? "stale-conflict" : message === "forbidden" ? "permission-denied" : "known-failure"} title={message === "preview" ? t("preview") : t(`errors.${message}`)} /> : null;
  return <Card className="admin-card business-profile-card">
    <CardHeader><div><CardTitle>{t("title")}</CardTitle><p>{t("description")}</p></div></CardHeader>
    <CardContent>
      {notice}
      <form className="business-profile-form" action={renameBusinessAction}>
        <input type="hidden" name="version" value={profile?.version ?? 0} />
        <Input id="business-profile-name" name="name" label={t("name")} defaultValue={profile?.name ?? ""} required maxLength={120} disabled={!canEdit || !profile} description={!profile ? t("preview") : !canEdit ? t("ownerOnly") : undefined} />
        <Button type="submit" disabled={!canEdit || !profile}>{t("save")}</Button>
      </form>
    </CardContent>
  </Card>;
}
