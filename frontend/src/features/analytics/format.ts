import { intlLocale, type AppLocale } from "@/i18n/locales";

/** Narrow no-break space: the thin space between thousands, "1 234 567". */
const thin = " ";
const currencySigns: Record<string, string> = { KZT: "₸", RUB: "₽", USD: "$", EUR: "€" };

function grouped(locale: AppLocale, value: number, options: Intl.NumberFormatOptions = {}): string {
  return new Intl.NumberFormat(intlLocale(locale), options).formatToParts(value).map((part) => part.type === "group" ? thin : part.type === "literal" && /\s/.test(part.value) ? thin : part.value).join("");
}

export function currencySign(currency: string): string { return currencySigns[currency] ?? currency; }

/** "1 234 567 ₸" in every language: whole tenge, thin-space thousands. */
export function formatMoney(locale: AppLocale, value: number, currency: string): string {
  return `${grouped(locale, Math.round(value), { maximumFractionDigits: 0 })}${thin}${currencySign(currency)}`;
}

/** Short money for chart axes: "120 млн ₸", "4,5 тыс. ₸", "120m ₸". */
export function formatMoneyShort(locale: AppLocale, value: number, currency: string): string {
  const number = value === 0 ? "0" : grouped(locale, value, { notation: "compact", maximumFractionDigits: value < 1000 ? 0 : 1 });
  return `${number}${thin}${currencySign(currency)}`;
}

export function formatCount(locale: AppLocale, value: number): string {
  return grouped(locale, Math.round(value), { maximumFractionDigits: 0 });
}

/** "+12 %" / "−3,1 %" with a real minus sign; unsigned ("3,1 %") where the words already say up or down. */
export function formatChange(locale: AppLocale, ratio: number, signed = true): string {
  const text = grouped(locale, Math.abs(ratio) * 100, { maximumFractionDigits: Math.abs(ratio) < 0.1 ? 1 : 0 });
  return `${signed ? (ratio > 0 ? "+" : ratio < 0 ? "−" : "") : ""}${text}${thin}%`;
}

function dateFormat(locale: AppLocale, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  return new Intl.DateTimeFormat(intlLocale(locale), { timeZone: "UTC", ...options });
}
function instant(day: string): Date { return new Date(`${day}T00:00:00Z`); }

/** "8 декабря 2025 г." / "8 December 2025". */
export function formatLongDay(locale: AppLocale, day: string): string { return dateFormat(locale, { day: "numeric", month: "long", year: "numeric" }).format(instant(day)); }
/** "8 дек." / "8 Dec". */
export function formatShortDay(locale: AppLocale, day: string): string { return dateFormat(locale, { day: "numeric", month: "short" }).format(instant(day)); }
/** "дек." / "Dec". */
export function formatShortMonth(locale: AppLocale, day: string): string { return dateFormat(locale, { month: "short" }).format(instant(day)); }
/** "декабрь 2025 г." / "December 2025". */
export function formatMonth(locale: AppLocale, day: string): string { return dateFormat(locale, { month: "long", year: "numeric" }).format(instant(day)); }
export function formatYear(locale: AppLocale, day: string): string { return dateFormat(locale, { year: "numeric" }).format(instant(day)); }
/** "Понедельник" / "Monday", and the short "Пн" / "Mon", capitalised to start a line. Monday is 0. */
export function formatWeekday(locale: AppLocale, weekdayIndex: number, width: "long" | "short"): string {
  const name = dateFormat(locale, { weekday: width }).format(instant(`2024-01-0${weekdayIndex + 1}`)); // 1 Jan 2024 was a Monday.
  return name.charAt(0).toLocaleUpperCase(intlLocale(locale)) + name.slice(1);
}
