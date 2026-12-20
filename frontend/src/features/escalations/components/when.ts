import { intlLocale, type AppLocale } from "@/i18n/locales";

/** Shop time: dates and times are shown as they are in Almaty. */
const timeZone = "Asia/Almaty";
const shopDay = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });

/** Which day a message was sent, seen from "now" in shop time, with the clock time and the date in the chosen language. */
export function describeWhen(iso: string, now: Date, locale: AppLocale): { readonly day: "today" | "yesterday" | "date"; readonly date: string; readonly time: string } {
  const at = new Date(iso);
  const time = new Intl.DateTimeFormat(intlLocale(locale), { hour: "2-digit", minute: "2-digit", timeZone }).format(at);
  const day = shopDay.format(at);
  if (day === shopDay.format(now)) return { day: "today", date: "", time };
  if (day === shopDay.format(new Date(now.getTime() - 86_400_000))) return { day: "yesterday", date: "", time };
  const sameYear = day.slice(0, 4) === shopDay.format(now).slice(0, 4);
  const date = new Intl.DateTimeFormat(intlLocale(locale), { day: "numeric", month: "long", ...(sameYear ? {} : { year: "numeric" }), timeZone }).format(at);
  return { day: "date", date, time };
}
