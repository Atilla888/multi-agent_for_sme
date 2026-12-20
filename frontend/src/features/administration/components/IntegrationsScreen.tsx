import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { StateNotice } from "@/components/ui";
import { ChannelsBoard } from "../channels/ChannelsBoard";
import type { IntegrationsScreenModel } from "../types";

/** Channels: the messengers where the assistant answers customers, connected by the owner right here. */
export function IntegrationsScreen({ model, now }: { readonly model: IntegrationsScreenModel; readonly now?: Date }) {
  const t = useTranslations("administration");
  return <div className="feature-page admin-screen integrations-screen">
    <PageHeader title={t("titles.channels")} description={t("integrations.description")} />
    {model.state === "ready"
      ? <ChannelsBoard initial={model.channels} canManage={model.canManage} now={now} />
      : model.state === "owner-only"
        ? <StateNotice state="permission-denied" title={t("integrations.ownerOnly.title")} description={t("integrations.ownerOnly.description")} />
        : <StateNotice state="dependency-unavailable" title={t("integrations.unavailable.title")} description={t("integrations.unavailable.description")} />}
  </div>;
}
