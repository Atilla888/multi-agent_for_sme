import Link from "next/link";
import { useTranslations } from "next-intl";
import { channelNames, StateNotice } from "@/components/ui";
import type { OrderDto } from "@/services/api/reads";

/** Says before staff write that the message cannot reach the customer, and where to fix it. */
export function ChannelNotConnected({ channel }: { readonly channel: NonNullable<OrderDto["channel"]> }) {
  const t = useTranslations("integration");
  // The website chat has no sender and nothing to connect, so there is no link to offer.
  if (channel === "WEB") return <StateNotice state="not-available" title={t("order.write.web")} description={t("order.write.webDescription")} />;
  const name = channelNames[channel];
  return <div className="channel-warning">
    <StateNotice state="not-configured" title={t("order.write.notConnected", { channel: name })} description={t("order.write.notConnectedDescription")} />
    <Link className="context-link" href="/integrations">{t("order.write.connect", { channel: name })}</Link>
  </div>;
}
