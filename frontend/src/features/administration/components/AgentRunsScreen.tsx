import type { ReactElement } from "react";
import { useTranslations } from "next-intl";
import type { AgentRunsScreenModel } from "../types";
import { ComingSoon } from "./ComingSoon";

/** AI activity: not recorded yet, so the screen says so instead of showing sample runs. */
export const AgentRunsScreen: (props: { readonly model: AgentRunsScreenModel }) => ReactElement = () => {
  const t = useTranslations("administration.titles");
  return <ComingSoon title={t("aiActivity")} />;
};
