import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle, EmptyState, Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import type { AppLocale } from "@/i18n/locales";
import { formatChange, formatCount, formatLongDay, formatMoney, formatMoneyShort, formatMonth, formatShortDay, formatShortMonth, formatWeekday, formatYear } from "../format";
import { change, weekday } from "../salesModel";
import { salesRanges, type BucketSize, type SalesBucket, type SalesDashboardModel, type SalesRange } from "../types";
import { BarChart, LineChart, type ChartPoint } from "./SalesCharts";

type Translator = ReturnType<typeof useTranslations<"analytics">>;

function bucketName(t: Translator, locale: AppLocale, bucket: SalesBucket, size: BucketSize): string {
  if (size === "day") return formatLongDay(locale, bucket.start);
  if (size === "week") return t("week", { from: formatShortDay(locale, bucket.start), to: formatShortDay(locale, bucket.end) });
  return formatMonth(locale, bucket.start);
}

/** Few enough axis labels to read: every day for a week, every few days for a month, quarters for years. */
function axisLabel(locale: AppLocale, bucket: SalesBucket, index: number, count: number, size: BucketSize): string {
  if (size === "month") {
    const month = bucket.start.slice(5, 7);
    if (count <= 12) return month === "01" && index > 0 ? formatYear(locale, bucket.start) : formatShortMonth(locale, bucket.start);
    if (!["01", "04", "07", "10"].includes(month)) return "";
    return month === "01" ? formatYear(locale, bucket.start) : formatShortMonth(locale, bucket.start);
  }
  const step = Math.max(1, Math.ceil(count / 8));
  return (count - 1 - index) % step === 0 ? formatShortDay(locale, bucket.start) : "";
}

function rangeHref(range: SalesRange, source: SalesDashboardModel["source"]): string {
  return `/analytics?${new URLSearchParams(source === "sample" ? { range, mode: "fixture" } : { range })}`;
}

function Kpi({ label, value, note, now, before, formatBefore, against, tone = true }: { readonly label: string; readonly value: string; readonly note: string; readonly now: number | null; readonly before: number | null | undefined; readonly formatBefore: (value: number) => string; readonly against: string | null; readonly tone?: boolean }) {
  const t = useTranslations("analytics");
  const locale = useLocale();
  const ratio = before === undefined ? null : change(now, before);
  const direction = ratio === null ? null : Math.abs(ratio) < 0.0005 ? "flat" : ratio > 0 ? "up" : "down";
  return <div className="sales-kpi">
    <p className="sales-kpi__label">{label}</p>
    <p className="sales-kpi__value">{value}</p>
    {direction && ratio !== null && against
      ? <p className={`sales-kpi__change sales-kpi__change--${tone ? direction : "flat"}`}>
        <span className="sales-kpi__arrow" aria-hidden="true">{direction === "up" ? "↑" : direction === "down" ? "↓" : "→"}</span>
        <strong>{direction === "flat" ? t("change.flat") : t(`change.${direction}`, { value: formatChange(locale, ratio, false) })}</strong>
        <span>{against}</span>
      </p>
      : null}
    <p className="sales-kpi__note">{direction && before !== null && before !== undefined ? t("change.before", { value: formatBefore(before) }) : note}</p>
  </div>;
}

/** The best-selling models of the period: a bar per model (revenue), items sold and share of the period's revenue. */
function TopModels({ model }: { readonly model: SalesDashboardModel }) {
  const t = useTranslations("analytics");
  const locale = useLocale();
  const current = model.breakdown?.current;
  const top = current?.topModels ?? [];
  const max = Math.max(1, ...top.map((item) => item.revenue));
  return <Card className="sales-card">
    <CardHeader><div><CardTitle>{t("models.title")}</CardTitle><p className="sales-card__note">{t("models.note")}</p></div></CardHeader>
    <CardContent>
      {!current ? <p className="sales-card__note">{t("models.unavailable")}</p> : !top.length ? <p className="sales-card__note">{t("models.empty")}</p> : <ol className="sales-models">
        {top.map((item, index) => <li key={item.name} className="sales-models__row">
          <span className="sales-best-days__rank" aria-hidden="true">{index + 1}</span>
          <span className="sales-models__name">{item.name}</span>
          <span className="sales-models__track" aria-hidden="true"><span className="sales-models__bar" style={{ width: `${(item.revenue / max) * 100}%` }} /></span>
          <span className="sales-models__figures">
            <strong>{formatMoney(locale, item.revenue, model.currency)}</strong>
            <span>{t("unitsValue", { value: formatCount(locale, item.units) })} · {t("models.share", { value: current.revenue > 0 ? formatChange(locale, item.revenue / current.revenue, false) : "—" })}</span>
          </span>
        </li>)}
      </ol>}
    </CardContent>
  </Card>;
}

function SalesFigures({ model }: { readonly model: SalesDashboardModel }) {
  const t = useTranslations("analytics");
  const locale = useLocale();
  const { totals, previous, currency, bucketSize } = model;
  const money = (value: number) => formatMoney(locale, value, currency);
  const pieces = (value: number) => t("unitsValue", { value: formatCount(locale, value) });
  const against = previous && model.range !== "all" ? t(`change.against.${model.range}`) : null;
  const before = previous?.totals;
  const orders = model.breakdown;

  const revenuePoints: ChartPoint[] = model.buckets.map((bucket, index) => ({
    key: bucket.start,
    axisLabel: axisLabel(locale, bucket, index, model.buckets.length, bucketSize),
    tooltip: `${bucketName(t, locale, bucket, bucketSize)}\n${t("tooltip.revenue", { value: money(bucket.revenue) })}\n${t("tooltip.units", { value: pieces(bucket.units) })}`,
    value: bucket.revenue,
  }));
  const unitPoints: ChartPoint[] = revenuePoints.map((point, index) => ({ ...point, value: model.buckets[index]!.units }));
  const averageBucket = model.buckets.length ? totals.revenue / model.buckets.length : 0;
  const bestWeekday = model.weekdays.reduce((best, day) => (day.averageRevenue > (model.weekdays[best]?.averageRevenue ?? -1) ? day.weekday : best), 0);
  const weekdayMax = Math.max(1, ...model.weekdays.map((day) => day.averageRevenue));

  return <>
    <section className="sales-kpis" aria-label={t("kpi.label")}>
      <Kpi label={t("kpi.revenue")} value={money(totals.revenue)} note={t("kpi.revenueNote")} now={totals.revenue} before={before?.revenue} formatBefore={money} against={against} />
      <Kpi label={t("kpi.units")} value={formatCount(locale, totals.units)} note={t("kpi.unitsNote")} now={totals.units} before={before?.units} formatBefore={(value) => formatCount(locale, value)} against={against} />
      <Kpi label={t("kpi.orders")} value={orders ? formatCount(locale, orders.current.orders) : "—"} note={orders ? t("kpi.ordersNote") : t("kpi.unavailable")} now={orders?.current.orders ?? null} before={orders?.previous ? orders.previous.orders : undefined} formatBefore={(value) => formatCount(locale, value)} against={against} />
      <Kpi label={t("kpi.averageCheck")} value={orders?.current.averageCheck != null ? money(orders.current.averageCheck) : "—"} note={orders ? t("kpi.averageCheckNote") : t("kpi.unavailable")} now={orders?.current.averageCheck ?? null} before={orders?.previous ? orders.previous.averageCheck : undefined} formatBefore={money} against={against} tone={false} />
    </section>

    <Card className="sales-card">
      <CardHeader><div><CardTitle>{t("charts.revenue")} <span className="sales-card__by">{t(`charts.by.${bucketSize}`)}</span></CardTitle><p className="sales-card__note">{t("charts.hint")}</p></div><span className="sales-legend"><span className="sales-legend__dash" aria-hidden="true" />{t("charts.average", { value: formatMoney(locale, averageBucket, currency) })}</span></CardHeader>
      <CardContent>
        <div className="sales-chart-scroll">
          <BarChart points={revenuePoints} title={`${t("charts.revenue")} ${t(`charts.by.${bucketSize}`)}`} description={t("charts.revenueDescription", { size: bucketSize })} formatTick={(value) => formatMoneyShort(locale, value, currency)} average={{ value: averageBucket }} />
        </div>
      </CardContent>
    </Card>

    <TopModels model={model} />

    <Card className="sales-card">
      <CardHeader><CardTitle>{t("charts.units")} <span className="sales-card__by">{t(`charts.by.${bucketSize}`)}</span></CardTitle></CardHeader>
      <CardContent>
        <div className="sales-chart-scroll">
          <LineChart points={unitPoints} title={`${t("charts.units")} ${t(`charts.by.${bucketSize}`)}`} description={t("charts.unitsDescription", { size: bucketSize })} formatTick={(value) => formatCount(locale, value)} />
        </div>
      </CardContent>
    </Card>

    <div className="sales-pair">
      <Card className="sales-card">
        <CardHeader><div><CardTitle>{t("charts.weekdays")}</CardTitle><p className="sales-card__note">{t("charts.weekdaysNote")}</p></div></CardHeader>
        <CardContent>
          <ol className="sales-weekdays">
            {model.weekdays.map((day) => <li key={day.weekday} className={day.weekday === bestWeekday && day.averageRevenue > 0 ? "sales-weekdays__row sales-weekdays__row--best" : "sales-weekdays__row"}>
              <span className="sales-weekdays__name">{formatWeekday(locale, day.weekday, "long")}{day.weekday === bestWeekday && day.averageRevenue > 0 ? <span className="sales-badge">{t("charts.bestWeekday")}</span> : null}</span>
              <span className="sales-weekdays__track" aria-hidden="true"><span className="sales-weekdays__bar" style={{ width: `${(day.averageRevenue / weekdayMax) * 100}%` }} /></span>
              <span className="sales-weekdays__value">{money(day.averageRevenue)}</span>
            </li>)}
          </ol>
        </CardContent>
      </Card>
      <Card className="sales-card">
        <CardHeader><div><CardTitle>{t("charts.bestDays")}</CardTitle><p className="sales-card__note">{t("charts.bestDaysNote")}</p></div></CardHeader>
        <CardContent>
          <ol className="sales-best-days">
            {model.bestDays.map((day, index) => <li key={day.day}>
              <span className="sales-best-days__rank" aria-hidden="true">{index + 1}</span>
              <span className="sales-best-days__day"><strong>{formatLongDay(locale, day.day)}</strong><span>{formatWeekday(locale, weekday(day.day), "long")}</span></span>
              <span className="sales-best-days__figures"><strong>{money(day.revenue)}</strong><span>{pieces(day.units)}</span></span>
            </li>)}
          </ol>
        </CardContent>
      </Card>
    </div>

    <details className="sales-details">
      <summary>{t("table.show")}</summary>
      <Table scrollLabel={t("table.show")} className="responsive-table sales-table">
        <TableCaption className="sr-only">{t("table.caption")}</TableCaption>
        <TableHeader><TableRow><TableHead>{bucketSize === "day" ? t("table.day") : t("table.period")}</TableHead><TableHead className="cell-number">{t("table.revenue")}</TableHead><TableHead className="cell-number">{t("table.units")}</TableHead><TableHead className="cell-number">{t("table.averagePrice")}</TableHead></TableRow></TableHeader>
        <TableBody>{[...model.buckets].reverse().map((bucket) => <TableRow key={bucket.start}>
          <TableCell data-label={t("table.period")}>{bucketName(t, locale, bucket, bucketSize)}</TableCell>
          <TableCell data-label={t("table.revenue")} className="cell-number">{money(bucket.revenue)}</TableCell>
          <TableCell data-label={t("table.units")} className="cell-number">{formatCount(locale, bucket.units)}</TableCell>
          <TableCell data-label={t("table.averagePrice")} className="cell-number">{bucket.units > 0 ? money(bucket.revenue / bucket.units) : "—"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details>
  </>;
}

/** Whole days between the last recorded sale and today. */
function staleDays(lastDay: string, now: Date = new Date()): number {
  return Math.floor((now.getTime() - Date.parse(`${lastDay}T00:00:00Z`)) / 86_400_000);
}

/** Reports: the owner's sales dashboard. Recorded, confirmed sales only — the product makes no forecasts. */
export function SalesDashboard({ model }: { readonly model: SalesDashboardModel }) {
  const t = useTranslations("analytics");
  const locale = useLocale();
  const empty = !model.from || !model.to || !model.lastDay;
  return <div className="feature-page business-screen sales-dashboard">
    <PageHeader title={t("title")} source={model.source} />
    <div className="sales-toolbar">
      <nav className="filter-chips sales-ranges" aria-label={t("rangeLabel")}>
        {salesRanges.map((range) => <Link key={range} href={rangeHref(range, model.source)} className={`filter-chip${range === model.range ? " filter-chip--active" : ""}`} aria-current={range === model.range ? "page" : undefined}>{t(`ranges.${range}`)}</Link>)}
      </nav>
      {!empty ? <p className="sales-period">
        <strong>{t("shown", { from: formatLongDay(locale, model.from!), to: formatLongDay(locale, model.to!) })}</strong>
        {model.range !== "all" ? <span>{model.previous ? t("comparedWith", { from: formatLongDay(locale, model.previous.from), to: formatLongDay(locale, model.previous.to) }) : t("noComparison")}</span> : null}
      </p> : null}
    </div>
    {!empty && staleDays(model.lastDay!) > 30 ? <div className="state-notice state-notice--warning" role="status">
      <div className="state-notice__body">
        <p className="state-notice__title">{t("stale", { day: formatLongDay(locale, model.lastDay!) })}</p>
        <p className="state-notice__description"><Link className="context-link" href="/documents#sales">{t("staleAction")}</Link></p>
      </div>
    </div> : null}
    {empty ? <EmptyState title={t("empty.title")} description={t("empty.description")} /> : <SalesFigures model={model} />}
    <p className="rule-note">
      {t("rule")}
      {!empty ? <> {t("lastDay", { day: formatLongDay(locale, model.lastDay!) })}</> : null}
      {model.otherCurrencies.length ? <> {t("otherCurrencies", { currencies: model.otherCurrencies.join(", ") })}</> : null}
    </p>
  </div>;
}
