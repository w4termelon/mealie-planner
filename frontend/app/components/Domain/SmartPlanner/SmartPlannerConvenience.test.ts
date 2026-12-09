import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import Convenience from "~/pages/household/smart-planner/convenience.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

const updateConvenience = vi.fn(async (_id: string, _body: unknown) => ({ error: null }));
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getConvenience: async () => ({
        data: [{ id: "c1", name: "Pizza", brand: "", feeds: 2, stock: 3, minStock: 1 }],
      }),
      updateConvenience: (id: string, body: unknown) => updateConvenience(id, body),
    },
  }),
}));

const TextField = {
  props: ["modelValue"],
  emits: ["update:modelValue"],
  template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
};

function mountPage() {
  vi.stubGlobal("definePageMeta", () => {});
  vi.stubGlobal("useSeoMeta", () => {});
  return mount(Convenience, { global: { stubs: { SmartPlannerSubNav: true }, components: { VTextField: TextField } } });
}

describe("smart planner convenience page", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });
  beforeEach(() => updateConvenience.mockClear());

  it("loads the stock list on mount", async () => {
    const w = mountPage();
    await flushPromises();
    expect(w.text()).toContain("Pizza");
    expect(w.find("[data-test=stock-c1]").text()).toBe("3");
  });

  it("edits an existing item", async () => {
    const w = mountPage();
    await flushPromises();
    await w.find("[data-test=edit-c1]").trigger("click");
    expect((w.find("[data-test=convenience-name]").element as HTMLInputElement).value).toBe("Pizza");

    await w.find("[data-test=convenience-name]").setValue("Pizza XL");
    await w.find("[data-test=convenience-submit]").trigger("click");
    await flushPromises();
    expect(updateConvenience).toHaveBeenCalledWith("c1", { name: "Pizza XL", brand: "", feeds: 2, stock: 3, minStock: 1 });
  });
});
