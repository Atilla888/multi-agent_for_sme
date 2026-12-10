import { intlLocale, type AppLocale } from "@/i18n/locales";

/** Dates on the live screens are shown in the shop's time zone. */
const shopTimeZone = "Asia/Almaty";

function parts(locale: AppLocale, value: string, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormatPart[] | null {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return null;
  return new Intl.DateTimeFormat(intlLocale(locale), { timeZone: shopTimeZone, ...options }).formatToParts(date);
}

function part(found: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return found.find((item) => item.type === type)?.value ?? "";
}

/** "30 декабря 2025" / "30 December 2025": day, month name and year, without the "г." tail. */
export function formatDay(locale: AppLocale, value: string): string {
  const found = parts(locale, value, { day: "numeric", month: "long", year: "numeric" });
  if (!found) return "";
  const dayMonth = new Intl.DateTimeFormat(intlLocale(locale), { timeZone: shopTimeZone, day: "numeric", month: "long" }).format(new Date(value));
  return `${dayMonth} ${part(found, "year")}`;
}

/** "30 декабря 2025, 22:54" / "30 December 2025, 22:54". */
export function formatDayTime(locale: AppLocale, value: string): string {
  const found = parts(locale, value, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  if (!found) return "";
  return `${formatDay(locale, value)}, ${part(found, "hour")}:${part(found, "minute")}`;
}

/** "30 дек., 22:54": short form for list rows. */
export function formatShortDayTime(locale: AppLocale, value: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "";
  return date.toLocaleString(intlLocale(locale), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: shopTimeZone });
}
