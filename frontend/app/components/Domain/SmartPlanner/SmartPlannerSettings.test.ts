import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import Settings from "~/pages/household/smart-planner/settings.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getSettings: async () => ({
        data: { defaultHorizonWeeks: 4, varietyWindowDays: 14, maxBatchDays: 3, effortByWeekday: {}, aiMoodEnabled: false, shoppingListId: null },
      }),
      getMembers: async () => ({ data: [] }),
      getTagDimensions: async () => ({ data: [] }),
      getRecipeProfiles: async () => ({ data: [] }),
    },
    households: { fetchMembers: async () => ({ data: { items: [] } }) },
    shopping: { lists: { getAll: async () => ({ data: { items: [{ id: "l1", name: "Groceries" }] } }) } },
    tags: { getAll: async () => ({ data: { items: [] } }) },
    recipes: { getAll: async () => ({ data: { items: [] } }) },
  }),
}));

function mountAs(flags: { canManageHousehold: boolean; canOrganize: boolean }) {
  vi.stubGlobal("definePageMeta", () => {});
  vi.stubGlobal("useSeoMeta", () => {});
  vi.stubGlobal("useMealieAuth", () => ({ user: ref(flags) }));
  return mount(Settings, { global: { stubs: { SmartPlannerSubNav: true } } });
}

describe("smart planner settings page", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it.each([
    [{ canManageHousehold: true, canOrganize: false }, { household: true, members: true, dimensions: false, profiles: false }],
    [{ canManageHousehold: false, canOrganize: true }, { household: false, members: false, dimensions: true, profiles: true }],
    [{ canManageHousehold: false, canOrganize: false }, { household: false, members: false, dimensions: false, profiles: false }],
  ])("hides sections by permission %o", async (flags, visible) => {
    const w = mountAs(flags);
    await flushPromises();
    for (const [section, shown] of Object.entries(visible)) {
      expect(w.find(`[data-test=section-${section}]`).exists()).toBe(shown);
    }
  });
});
