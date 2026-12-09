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
