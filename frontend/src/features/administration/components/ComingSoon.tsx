import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { EmptyState } from "@/components/ui";

/** A screen whose records have no source yet: its title and one honest line, nothing else. */
export function ComingSoon({ title }: { readonly title: string }) {
  const t = useTranslations("administration.comingSoon");
  return <div className="feature-page admin-screen"><PageHeader title={title} /><section className="card"><EmptyState title={t("title")} description={t("description")} /></section></div>;
}
