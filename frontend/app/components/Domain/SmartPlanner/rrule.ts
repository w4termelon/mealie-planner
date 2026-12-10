export type RrulePreset = "weekly" | "everyNWeeks" | "monthlyNth" | "monthlyLast" | "once";
export const WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"] as const;
export type WeekdayCode = (typeof WEEKDAY_CODES)[number];

export interface RruleInput {
  preset: RrulePreset;
  weekday?: WeekdayCode;
  interval?: number;
  nth?: number;
}

export function buildRrule({ preset, weekday = "MO", interval = 1, nth = 1 }: RruleInput): string {
  switch (preset) {
    case "weekly":
      return `FREQ=WEEKLY;BYDAY=${weekday}`;
    case "everyNWeeks":
      return `FREQ=WEEKLY;INTERVAL=${interval};BYDAY=${weekday}`;
    case "monthlyNth":
      return `FREQ=MONTHLY;BYDAY=${nth}${weekday}`;
    case "monthlyLast":
      return `FREQ=MONTHLY;BYDAY=-1${weekday}`;
    case "once":
      return "FREQ=DAILY;COUNT=1";
  }
}

/** The preset that builds `rrule`, or null when no preset does (a rule made outside this form). */
export function parseRrule(rrule: string): RruleInput | null {
  const day = `(${WEEKDAY_CODES.join("|")})`;
  let m: RegExpMatchArray | null;
  if (rrule === "FREQ=DAILY;COUNT=1") return { preset: "once" };
  if ((m = rrule.match(new RegExp(`^FREQ=WEEKLY;BYDAY=${day}$`)))) return { preset: "weekly", weekday: m[1] as WeekdayCode };
  if ((m = rrule.match(new RegExp(`^FREQ=WEEKLY;INTERVAL=(\\d+);BYDAY=${day}$`))))
    return { preset: "everyNWeeks", interval: Number(m[1]), weekday: m[2] as WeekdayCode };
  if ((m = rrule.match(new RegExp(`^FREQ=MONTHLY;BYDAY=([1-4])${day}$`))))
    return { preset: "monthlyNth", nth: Number(m[1]), weekday: m[2] as WeekdayCode };
  if ((m = rrule.match(new RegExp(`^FREQ=MONTHLY;BYDAY=-1${day}$`)))) return { preset: "monthlyLast", weekday: m[1] as WeekdayCode };
  return null;
}
