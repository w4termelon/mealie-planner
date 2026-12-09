import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it, vi } from "vitest";
import SmartPlannerFilterPanel from "./SmartPlannerFilterPanel.vue";
import { useSmartPlannerFilters } from "~/composables/use-smart-planner-filters";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getTagDimensions: async () => ({
        data: [
          { tagId: "t1", dimension: "cuisine" },
          { tagId: "t2", dimension: "cuisine" },
          { tagId: "t3", dimension: "mood" },
          { tagId: "t4", dimension: "flavor" },
        ],
      }),
    },
    tags: {
      getAll: async () => ({
        data: {
          items: [
            { id: "t1", name: "Korean" },
            { id: "t2", name: "Italian" },
            { id: "t3", name: "Cozy" },
            { id: "t4", name: "Spicy" },
            { id: "t5", name: "Untagged" },
          ],
        },
      }),
    },
  }),
}));

describe("SmartPlannerFilterPanel", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("renders one chip group per dimension plus effort, hiding tags without a dimension", async () => {
    const w = mount(SmartPlannerFilterPanel, { props: { filters: useSmartPlannerFilters() } });
    await flushPromises();
    for (const dim of ["cuisine", "mood", "flavor", "effort"]) {
      expect(w.find(`[data-test=filter-group-${dim}]`).exists()).toBe(true);
    }
    expect(w.find("[data-test=filter-group-cuisine]").text()).toContain("Korean");
    expect(w.find("[data-test=filter-group-cuisine]").text()).toContain("Italian");
    expect(w.text()).not.toContain("Untagged");
  });

  it("toggles a tag id on chip click", async () => {
    const filters = useSmartPlannerFilters();
    const w = mount(SmartPlannerFilterPanel, { props: { filters } });
    await flushPromises();
    await w.find("[data-test=filter-chip-cuisine-t1]").trigger("click");
    expect(filters.toRequest().cuisine).toEqual(["t1"]);
  });
});
