import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import SmartPlannerDayDialog from "./SmartPlannerDayDialog.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const suggestions = vi.fn(async () => ({ data: [] }));
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({ smartPlanner: { suggestions: (...args: unknown[]) => (suggestions as (...a: unknown[]) => unknown)(...args) } }),
}));

const day = { date: "2026-12-10", kind: "cook", note: "n", locked: false };

function mountDialog(modelValue: boolean, withDay: boolean) {
  return mount(SmartPlannerDayDialog, {
    props: { modelValue, day: withDay ? (day as never) : null },
    global: { stubs: { SmartPlannerFilterPanel: true } },
  });
}

describe("SmartPlannerDayDialog", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  beforeEach(() => suggestions.mockClear());

  it.each([[false, false], [false, true], [true, false]])("mounts closed/without day (open=%s, day=%s) and requests nothing", async (open, withDay) => {
    expect(() => mountDialog(open, withDay)).not.toThrow();
    await flushPromises();
    expect(suggestions).not.toHaveBeenCalled();
  });

  it("requests suggestions once when mounted open with a day", async () => {
    mountDialog(true, true);
    await flushPromises();
    expect(suggestions).toHaveBeenCalledTimes(1);
    expect(suggestions.mock.calls[0]![0]).toBe(day.date);
  });
});
