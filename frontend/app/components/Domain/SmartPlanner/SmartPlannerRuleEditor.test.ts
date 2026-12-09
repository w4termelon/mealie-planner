import { describe, expect, it } from "vitest";
import { buildRrule } from "./rrule";

describe("buildRrule", () => {
  it.each([
    [{ preset: "weekly", weekday: "FR" }, "FREQ=WEEKLY;BYDAY=FR"],
    [{ preset: "everyNWeeks", weekday: "MO", interval: 2 }, "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO"],
    [{ preset: "monthlyNth", weekday: "WE", nth: 2 }, "FREQ=MONTHLY;BYDAY=2WE"],
    [{ preset: "monthlyLast", weekday: "WE" }, "FREQ=MONTHLY;BYDAY=-1WE"],
    [{ preset: "once" }, "FREQ=DAILY;COUNT=1"],
  ] as const)("builds %o", (input, rrule) => expect(buildRrule(input)).toBe(rrule));
});
