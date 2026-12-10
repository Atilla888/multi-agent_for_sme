import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Badge, Card, CardContent, CardHeader, CardTitle, ChannelIcon } from "@/components/ui";
import type { ChannelCardView, IntegrationsScreenModel } from "../types";

function ChannelCard({ item }: { readonly item: ChannelCardView }) {
  const t = useTranslations("administration.integrations");
  return <Card className="admin-card integration-card">
    <CardHeader>
      <div className="integration-card__title"><ChannelIcon channel={item.channel} size={20} /><CardTitle>{t(`channels.${item.channel}`)}</CardTitle></div>
      {item.availability === "coming-soon" ? <Badge>{t("soon")}</Badge> : null}
    </CardHeader>
    <CardContent><p className="muted-copy">{item.availability === "on-request" ? t("onRequest") : t("soonNote")}</p></CardContent>
  </Card>;
}

/** Channels: the messengers where the assistant answers customers, and how each one gets switched on. */
export function IntegrationsScreen({ model }: { readonly model: IntegrationsScreenModel }) {
  const t = useTranslations("administration");
  return <div className="feature-page admin-screen integrations-screen">
    <PageHeader title={t("titles.channels")} description={t("integrations.description")} />
    <div className="admin-card-grid">{model.items.map((item) => <ChannelCard item={item} key={item.id} />)}</div>
  </div>;
}
