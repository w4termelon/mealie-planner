import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it, vi } from "vitest";
import Convenience from "~/pages/household/smart-planner/convenience.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getConvenience: async () => ({
        data: [{ id: "c1", name: "Pizza", brand: "", feeds: 2, stock: 3, minStock: 1 }],
      }),
    },
  }),
}));

describe("smart planner convenience page", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("loads the stock list on mount", async () => {
    vi.stubGlobal("definePageMeta", () => {});
    vi.stubGlobal("useSeoMeta", () => {});
    const w = mount(Convenience, { global: { stubs: { SmartPlannerSubNav: true } } });
    await flushPromises();
    expect(w.text()).toContain("Pizza");
    expect(w.find("[data-test=stock-c1]").text()).toBe("3");
  });
});
