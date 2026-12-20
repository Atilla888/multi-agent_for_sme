import type { ReactNode } from "react";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { isLocale, localeNames } from "@/i18n/locales";
import type { SettingsScreenModel } from "../types";

/** Settings: the business name (editable by the owner) and how dates and the interface are shown. */
export function SettingsScreen({ model, profile }: { readonly model: SettingsScreenModel; readonly profile?: ReactNode }) {
  const t = useTranslations("administration");
  const locale = useLocale();
  return <div className="feature-page admin-screen settings-screen">
    <PageHeader title={t("titles.settings")} />
    {profile}
    <Card className="admin-card">
      <CardHeader><div><CardTitle>{t("settings.region.title")}</CardTitle></div></CardHeader>
      <CardContent>
        <dl className="admin-facts">
          <div><dt>{t("settings.region.timeZone")}</dt><dd><strong>{t(`settings.region.timeZones.${model.timeZone}`)}</strong></dd></div>
          <div><dt>{t("settings.region.language")}</dt><dd><strong>{isLocale(locale) ? localeNames[locale] : locale}</strong><span>{t("settings.region.languageHint")}</span></dd></div>
        </dl>
      </CardContent>
    </Card>
  </div>;
}
