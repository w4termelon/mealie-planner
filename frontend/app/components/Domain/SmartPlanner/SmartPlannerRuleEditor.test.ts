import { describe, expect, it } from "vitest";
import { buildRrule, parseRrule } from "./rrule";

describe("buildRrule", () => {
  it.each([
    [{ preset: "weekly", weekday: "FR" }, "FREQ=WEEKLY;BYDAY=FR"],
    [{ preset: "everyNWeeks", weekday: "MO", interval: 2 }, "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO"],
    [{ preset: "monthlyNth", weekday: "WE", nth: 2 }, "FREQ=MONTHLY;BYDAY=2WE"],
    [{ preset: "monthlyLast", weekday: "WE" }, "FREQ=MONTHLY;BYDAY=-1WE"],
    [{ preset: "once" }, "FREQ=DAILY;COUNT=1"],
  ] as const)("builds %o", (input, rrule) => expect(buildRrule(input)).toBe(rrule));
});

describe("parseRrule", () => {
  it.each([
    { preset: "weekly", weekday: "FR" },
    { preset: "everyNWeeks", weekday: "MO", interval: 3 },
    { preset: "monthlyNth", weekday: "WE", nth: 2 },
    { preset: "monthlyLast", weekday: "WE" },
    { preset: "once" },
  ] as const)("reads back %o", input => expect(parseRrule(buildRrule(input))).toMatchObject(input));

  it.each(["", "FREQ=YEARLY;BYMONTH=1", "FREQ=WEEKLY;BYDAY=MO,TU", "FREQ=MONTHLY;BYDAY=5FR"])(
    "returns null for %s, which no preset builds",
    rrule => expect(parseRrule(rrule)).toBeNull(),
  );
});
