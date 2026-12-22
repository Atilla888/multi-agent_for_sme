import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle, EmptyState, Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui";
import { bucketName, modelRows, trendView, weekdayRows } from "../chartView";
import { formatChange, formatCount, formatLongDay, formatMoney, formatWeekday } from "../format";
import { change, weekday } from "../salesModel";
import { salesRanges, type SalesDashboardModel, type SalesRange } from "../types";
import { BarRows, TopModels } from "./BarRows";
import { TrendChart } from "./TrendChart";
import "@/styles/charts.css";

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

function SalesFigures({ model }: { readonly model: SalesDashboardModel }) {
  const t = useTranslations("analytics");
  const locale = useLocale();
  const { totals, previous, currency, bucketSize, comparison } = model;
  const money = (value: number) => formatMoney(locale, value, currency);
  const pieces = (value: number) => t("unitsValue", { value: formatCount(locale, value) });
  const against = previous && model.range !== "all" ? t(`change.against.${model.range}`) : null;
  const before = previous?.totals;
  const orders = model.breakdown;

  return <>
    <section className="sales-kpis" aria-label={t("kpi.label")}>
      <Kpi label={t("kpi.revenue")} value={money(totals.revenue)} note={t("kpi.revenueNote")} now={totals.revenue} before={before?.revenue} formatBefore={money} against={against} />
      <Kpi label={t("kpi.units")} value={formatCount(locale, totals.units)} note={t("kpi.unitsNote")} now={totals.units} before={before?.units} formatBefore={(value) => formatCount(locale, value)} against={against} />
      <Kpi label={t("kpi.orders")} value={orders ? formatCount(locale, orders.current.orders) : "—"} note={orders ? t("kpi.ordersNote") : t("kpi.unavailable")} now={orders?.current.orders ?? null} before={orders?.previous ? orders.previous.orders : undefined} formatBefore={(value) => formatCount(locale, value)} against={against} />
      <Kpi label={t("kpi.averageCheck")} value={orders?.current.averageCheck != null ? money(orders.current.averageCheck) : "—"} note={orders ? t("kpi.averageCheckNote") : t("kpi.unavailable")} now={orders?.current.averageCheck ?? null} before={orders?.previous ? orders.previous.averageCheck : undefined} formatBefore={money} against={against} tone={false} />
    </section>

    <TrendChart view={trendView(t, locale, model)} bucketSize={bucketSize} />

    <TopModels rows={modelRows(t, locale, model)} available={Boolean(orders)} />

    <div className="sales-pair">
      <Card className="sales-card">
        <CardHeader><div><CardTitle>{t("charts.weekdays")}</CardTitle><p className="sales-card__note">{t("charts.weekdaysNote")}</p></div></CardHeader>
        <CardContent>
          <BarRows rows={weekdayRows(t, locale, model)} label={t("charts.weekdays")} />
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
        <TableHeader><TableRow><TableHead>{bucketSize === "day" ? t("table.day") : t("table.period")}</TableHead><TableHead className="cell-number">{t("table.revenue")}</TableHead><TableHead className="cell-number">{t("table.units")}</TableHead><TableHead className="cell-number">{t("table.averagePrice")}</TableHead>{comparison ? <><TableHead className="cell-number">{t(`table.earlierRevenue.${comparison.kind}`)}</TableHead><TableHead className="cell-number">{t(`table.earlierUnits.${comparison.kind}`)}</TableHead></> : null}</TableRow></TableHeader>
        <TableBody>{model.buckets.map((bucket, index) => ({ bucket, earlier: comparison?.buckets[index] ?? null })).reverse().map(({ bucket, earlier }) => <TableRow key={bucket.start}>
          <TableCell data-label={t("table.period")}>{bucketName(t, locale, bucket, bucketSize)}</TableCell>
          <TableCell data-label={t("table.revenue")} className="cell-number">{money(bucket.revenue)}</TableCell>
          <TableCell data-label={t("table.units")} className="cell-number">{formatCount(locale, bucket.units)}</TableCell>
          <TableCell data-label={t("table.averagePrice")} className="cell-number">{bucket.units > 0 ? money(bucket.revenue / bucket.units) : "—"}</TableCell>
          {comparison ? <>
            <TableCell data-label={t(`table.earlierRevenue.${comparison.kind}`)} className="cell-number">{earlier ? money(earlier.revenue) : "—"}</TableCell>
            <TableCell data-label={t(`table.earlierUnits.${comparison.kind}`)} className="cell-number">{earlier ? formatCount(locale, earlier.units) : "—"}</TableCell>
          </> : null}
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
