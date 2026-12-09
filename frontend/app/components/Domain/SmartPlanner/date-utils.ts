const MAX_DAYS = 366;

/** Local "YYYY-MM-DD" (toISOString would shift the day for users ahead of or behind UTC). */
export function localDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function parseDate(date: string): Date {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(y!, m! - 1, d);
}

export function addDays(d: Date, days: number): Date {
  const out = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  out.setDate(out.getDate() + days);
  return out;
}

/** Last day of a plan of `count` weeks or months starting on `start`, capped at 366 days. */
export function rangeEnd(start: string, count: number, unit: "weeks" | "months"): string {
  const from = parseDate(start);
  let to: Date;
  if (unit === "weeks") {
    to = addDays(from, count * 7 - 1);
  }
  else {
    // same day next period, clamped (31 Jan + 1 month is 28 Feb), minus one day
    const last = new Date(from.getFullYear(), from.getMonth() + count + 1, 0).getDate();
    to = addDays(new Date(from.getFullYear(), from.getMonth() + count, Math.min(from.getDate(), last)), -1);
  }
  const cap = addDays(from, MAX_DAYS - 1);
  return localDate(to > cap ? cap : to);
}

export function dayLabel(date: string, locale: string): string {
  return parseDate(date).toLocaleDateString(locale, { weekday: "short", day: "numeric", month: "short" });
}

/** Every date from `from` to `to`, inclusive. */
export function eachDate(from: string, to: string): string[] {
  const out: string[] = [];
  for (let d = parseDate(from); localDate(d) <= to; d = addDays(d, 1)) out.push(localDate(d));
  return out;
}

/** Parses an optional `?date=YYYY-MM-DD` query value; anything that is not a real calendar date gives null. */
export function dateFromQuery(value: unknown): Date | null {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const d = parseDate(value);
  return localDate(d) === value ? d : null;
}
