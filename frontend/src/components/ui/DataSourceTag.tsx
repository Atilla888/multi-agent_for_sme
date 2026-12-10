import { useTranslations } from "next-intl";
import { Icon } from "./Icon";

export type DataSource = "sample" | "live";

/** Marks screens that show example records. Live data is the normal case, so it gets no tag. */
export function DataSourceTag({ source }: { readonly source: DataSource }) {
  const t = useTranslations("common.dataSource");
  if (source === "live") return null;
  const label = t(`${source}.label`);
  const title = t(`${source}.title`);
  return (
    <span className={`source-tag source-tag--${source}`} title={title}>
      <Icon name={source === "sample" ? "info" : "check"} size={14} />
      {label}
      <span className="sr-only">: {title}</span>
    </span>
  );
}
