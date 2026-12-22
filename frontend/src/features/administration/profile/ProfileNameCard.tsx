import { useTranslations } from "next-intl";
import { defaultProfileName } from "@/components/layout/sessionDisplay";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, StateNotice } from "@/components/ui";
import { renameProfileAction } from "./actions";
import { profileNameMax, type ProfileNameModel } from "./model";

/** The signed-in person's own name, shown at the bottom of the side menu. Everyone edits only their own. */
export function ProfileNameCard({ model }: { readonly model: ProfileNameModel }) {
  const t = useTranslations("administration.settings.person");
  const { name, canEdit, message } = model;
  const error = message === "saved" || message === "preview" || message === null ? null : message === "stale" ? "failed" : message;
  return <Card className="admin-card business-profile-card" id="profile">
    <CardHeader><div><CardTitle>{t("title")}</CardTitle><p>{t("description", { fallback: defaultProfileName })}</p></div></CardHeader>
    <CardContent>
      {message === "saved" ? <StateNotice state="success" title={t("saved")} description={t("savedHint")} /> : null}
      {error ? <StateNotice state={error === "forbidden" ? "permission-denied" : "known-failure"} title={t(`errors.${error}`)} /> : null}
      <form className="business-profile-form" action={renameProfileAction}>
        <Input key={name ?? ""} id="profile-name" name="name" label={t("name")} defaultValue={name ?? ""} placeholder={defaultProfileName} autoComplete="name" required maxLength={profileNameMax} disabled={!canEdit} description={canEdit ? undefined : t("preview")} />
        <Button type="submit" disabled={!canEdit}>{t("save")}</Button>
      </form>
    </CardContent>
  </Card>;
}
