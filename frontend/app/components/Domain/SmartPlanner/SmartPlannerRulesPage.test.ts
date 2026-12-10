import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it, vi } from "vitest";
import Rules from "~/pages/household/smart-planner/rules.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const rule = {
  id: "r1",
  kind: "eat_out",
  rrule: "FREQ=MONTHLY;BYDAY=-1WE",
  startDate: "2026-12-10",
  endDate: null,
  active: true,
  label: "Sushifreunde",
};
const updateRule = vi.fn(async (_id: string, _body: unknown) => ({ data: rule, error: null }));
const createRule = vi.fn(async (_body: unknown) => ({ data: rule, error: null }));

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getRules: async () => ({ data: [rule] }),
      updateRule: (id: string, body: unknown) => updateRule(id, body),
      createRule: (body: unknown) => createRule(body),
    },
  }),
}));

// Vuetify is not installed in unit tests: a button stand-in that passes clicks on
const VBtn = { emits: ["click"], template: `<button @click="$emit('click')"><slot /></button>` };

function mountPage() {
  vi.stubGlobal("definePageMeta", () => {});
  vi.stubGlobal("useSeoMeta", () => {});
  return mount(Rules, { global: { stubs: { SmartPlannerSubNav: true }, components: { VBtn } } });
}

describe("smart planner rules page", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("edits an existing rule in the form and saves it under its id", async () => {
    const w = mountPage();
    await flushPromises();
    expect(w.text()).toContain("Last Wednesday of the month");
    expect(w.text()).not.toContain("FREQ=");
    await w.find("[data-test=edit-r1]").trigger("click");
    expect(w.find("[data-test=rule-form]").text()).toContain(enUS.rules["edit-title"]);

    await w.find("[data-test=rule-submit]").trigger("click");
    await flushPromises();
    expect(createRule).not.toHaveBeenCalled();
    expect(updateRule).toHaveBeenCalledWith("r1", {
      kind: "eat_out",
      rrule: "FREQ=MONTHLY;BYDAY=-1WE",
      startDate: "2026-12-10",
      endDate: null,
      active: true,
      label: "Sushifreunde",
    });
    expect(w.find("[data-test=rule-cancel]").exists()).toBe(false); // back to adding
  });
});
