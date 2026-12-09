import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import SmartPlannerDayDialog from "./SmartPlannerDayDialog.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const suggestions = vi.fn(async () => ({ data: [] }));
const patchDay = vi.fn(async (_date: string, _body: unknown) => ({ error: null }));
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      suggestions: (...args: unknown[]) => (suggestions as (...a: unknown[]) => unknown)(...args),
      patchDay: (date: string, body: unknown) => patchDay(date, body),
    },
  }),
}));

const day = { date: "2026-12-10", kind: "cook", note: "n", locked: false };

// Vuetify is not installed in unit tests: minimal v-model stand-ins for the controls under test
const inputs = {
  VTextField: {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
  },
  VSwitch: {
    props: ["modelValue"],
    emits: ["update:modelValue"],
    template: `<input type="checkbox" :checked="modelValue" @change="$emit('update:modelValue', $event.target.checked)" />`,
  },
  VBtn: { template: "<button><slot /></button>" },
};

function mountDialog(modelValue: boolean, withDay: boolean) {
  return mount(SmartPlannerDayDialog, {
    props: { modelValue, day: withDay ? (day as never) : null },
    global: { stubs: { SmartPlannerFilterPanel: true }, components: inputs },
  });
}

describe("SmartPlannerDayDialog", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  beforeEach(() => {
    suggestions.mockClear();
    patchDay.mockClear();
  });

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

  it("saves only the fields that changed", async () => {
    const w = mountDialog(true, true);
    await flushPromises();
    await w.find("[data-test=day-lock]").setValue(true);
    await w.find("[data-test=day-save]").trigger("click");
    await flushPromises();
    expect(patchDay).toHaveBeenCalledWith(day.date, { locked: true });

    await w.find("[data-test=day-note]").setValue("Guests");
    await w.find("[data-test=day-lock]").setValue(false);
    await w.find("[data-test=day-save]").trigger("click");
    await flushPromises();
    expect(patchDay).toHaveBeenLastCalledWith(day.date, { note: "Guests" });
  });

  it("sends nothing when nothing changed", async () => {
    const w = mountDialog(true, true);
    await flushPromises();
    await w.find("[data-test=day-save]").trigger("click");
    await flushPromises();
    expect(patchDay).not.toHaveBeenCalled();
    expect(w.emitted("update:modelValue")?.at(-1)).toEqual([false]);
  });
});
