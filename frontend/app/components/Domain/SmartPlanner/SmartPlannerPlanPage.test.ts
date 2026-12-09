import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import PlanPage from "~/pages/household/smart-planner/index.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const shuffle = vi.fn(async (_body: unknown) => ({ error: null }));
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getPlan: async () => ({ data: [] }),
      shuffle: (body: unknown) => shuffle(body),
    },
  }),
}));

const ConfirmStub = { emits: ["confirm"], template: `<button data-test="confirm-shuffle" @click="$emit('confirm')" />` };

function mountPage() {
  vi.stubGlobal("definePageMeta", () => {});
  vi.stubGlobal("useSeoMeta", () => {});
  vi.stubGlobal("useRoute", () => ({ query: {} }));
  return mount(PlanPage, {
    global: {
      stubs: {
        SmartPlannerSubNav: true,
        SmartPlannerCalendar: true,
        SmartPlannerDayDialog: true,
        SmartPlannerGenerateDialog: true,
        SmartPlannerMoodDialog: true,
        BaseDialog: ConfirmStub,
      },
    },
  });
}

describe("smart planner plan page", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  afterEach(() => {
    vi.useRealTimers();
    shuffle.mockClear();
  });

  it("shuffles from today when the visible week started before it", async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 9, 12), toFake: ["Date"] }); // Wednesday
    const w = mountPage();
    await flushPromises();
    await w.find("[data-test=confirm-shuffle]").trigger("click");
    await flushPromises();
    expect(shuffle).toHaveBeenCalledWith({ from: "2026-12-09", to: "2026-12-13" });
  });
});
