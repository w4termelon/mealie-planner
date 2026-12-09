import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import SmartPlannerMoodDialog from "./SmartPlannerMoodDialog.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const moods = [
  { id: "m1", dateFrom: "2026-12-01", dateTo: "2026-12-08", moodTagIds: ["t1"], aiPrompt: null },
  { id: "m2", dateFrom: "2026-12-20", dateTo: "2026-12-24", moodTagIds: [], aiPrompt: "cozy" },
];
const deleteMood = vi.fn(async (_id: string) => ({ error: null }));
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getTagDimensions: async () => ({ data: [{ tagId: "t1", dimension: "mood" }] }),
      getMoods: async () => ({ data: moods }),
      deleteMood: (id: string) => deleteMood(id),
    },
    tags: { getAll: async () => ({ data: { items: [{ id: "t1", name: "Cozy" }] } }) },
  }),
}));

const TextField = {
  props: ["modelValue"],
  emits: ["update:modelValue"],
  template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
};

function mountDialog() {
  return mount(SmartPlannerMoodDialog, {
    props: { modelValue: true, from: "2026-12-07", to: "2026-12-13" },
    global: { components: { VTextField: TextField } },
  });
}

describe("SmartPlannerMoodDialog", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  afterEach(() => {
    vi.useRealTimers();
    deleteMood.mockClear();
  });

  it("starts the new period today at the earliest", async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 9, 12), toFake: ["Date"] });
    const w = mountDialog();
    await flushPromises();
    expect((w.find("[data-test=mood-from]").element as HTMLInputElement).value).toBe("2026-12-09");
  });

  it("lists the periods overlapping the visible range and deletes one", async () => {
    const w = mountDialog();
    await flushPromises();
    expect(w.findAll("[data-test=mood-period]")).toHaveLength(1);
    expect(w.find("[data-test=mood-period]").text()).toContain("Cozy");

    await w.find("[data-test=mood-delete-m1]").trigger("click");
    await flushPromises();
    expect(deleteMood).toHaveBeenCalledWith("m1");
    expect(w.emitted("saved")).toHaveLength(1);
  });
});
