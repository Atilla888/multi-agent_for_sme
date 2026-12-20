import type { ReactElement } from "react";
import { useTranslations } from "next-intl";
import type { AuditScreenModel } from "../types";
import { ComingSoon } from "./ComingSoon";

/** Activity log: not recorded yet, so the screen says so instead of showing sample entries. */
export const AuditScreen: (props: { readonly model: AuditScreenModel }) => ReactElement = () => {
  const t = useTranslations("administration.titles");
  return <ComingSoon title={t("activityLog")} />;
};
