import { describe, expect, it } from "vitest";
import { dateFromQuery, localDate, rangeEnd } from "./date-utils";

describe("date-utils", () => {
  it("formats local dates without UTC shift", () => {
    expect(localDate(new Date(2026, 11, 9, 23, 30))).toBe("2026-12-09");
  });

  it.each([
    ["2026-12-10", 1, "weeks", "2026-12-16"],
    ["2026-12-10", 2, "months", "2027-02-09"],
    ["2026-01-31", 1, "months", "2026-02-27"],
    ["2026-12-10", 12, "months", "2027-12-09"],
    ["2028-01-01", 12, "months", "2028-12-31"],
  ] as const)("rangeEnd %s +%i %s", (start, count, unit, expected) => {
    expect(rangeEnd(start, count, unit)).toBe(expected);
  });
});

describe("dateFromQuery", () => {
  it("parses a valid date and rejects invalid values", () => {
    expect(localDate(dateFromQuery("2026-12-09")!)).toBe("2026-12-09");
    expect(dateFromQuery("2026-02-31")).toBeNull();
    expect(dateFromQuery("nope")).toBeNull();
    expect(dateFromQuery(["2026-12-09"])).toBeNull();
    expect(dateFromQuery(undefined)).toBeNull();
  });
});
