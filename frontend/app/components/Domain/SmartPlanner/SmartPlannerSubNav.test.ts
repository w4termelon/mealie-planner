import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import SmartPlannerSubNav from "./SmartPlannerSubNav.vue";

const Tabs = { props: ["modelValue"], template: `<div :data-active="modelValue"><slot /></div>` };
const Tab = { props: ["value", "to"], template: `<a :data-value="value"><slot /></a>` };

describe("SmartPlannerSubNav", () => {
  it.each([
    ["/household/smart-planner", "/household/smart-planner"],
    ["/household/smart-planner/", "/household/smart-planner"],
    ["/household/smart-planner/find", "/household/smart-planner/find"],
  ])("marks the tab of %s active", (path, active) => {
    vi.stubGlobal("useRoute", () => ({ path }));
    const w = mount(SmartPlannerSubNav, { global: { components: { VTabs: Tabs, VTab: Tab } } });
    expect(w.find("[data-test=smart-planner-nav]").attributes("data-active")).toBe(active);
    expect(w.find(`[data-value="${active}"]`).exists()).toBe(true);
  });
});
