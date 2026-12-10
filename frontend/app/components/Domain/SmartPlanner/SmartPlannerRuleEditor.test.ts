import { beforeAll, describe, expect, it } from "vitest";
import { buildRrule, describeRrule, parseRrule } from "./rrule";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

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

describe("describeRrule", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  const t = (key: string, params?: Record<string, unknown>) => i18n.global.t(key, params ?? {});

  it.each([
    ["FREQ=WEEKLY;BYDAY=FR", "Every Friday"],
    ["FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", "Every 2 weeks on Monday"],
    ["FREQ=MONTHLY;BYDAY=2WE", "Second Wednesday of the month"],
    ["FREQ=MONTHLY;BYDAY=-1WE", "Last Wednesday of the month"],
    ["FREQ=DAILY;COUNT=1", "Once"],
    ["FREQ=YEARLY;BYMONTH=1", "FREQ=YEARLY;BYMONTH=1"],
  ])("describes %s", (rrule, text) => expect(describeRrule(rrule, t, "en-US")).toBe(text));
});
