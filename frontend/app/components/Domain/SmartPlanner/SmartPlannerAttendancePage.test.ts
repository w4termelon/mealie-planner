import { flushPromises, mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import Attendance from "~/pages/household/smart-planner/attendance.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    smartPlanner: {
      getMembers: async () => ({ data: [] }),
      getAttendancePattern: async () => ({ data: [] }),
      getAttendanceExceptions: async () => ({ data: [] }),
    },
  }),
}));

function mountAs(canManageHousehold: boolean) {
  vi.stubGlobal("definePageMeta", () => {});
  vi.stubGlobal("useSeoMeta", () => {});
  vi.stubGlobal("useMealieAuth", () => ({ user: ref({ canManageHousehold }) }));
  return mount(Attendance, { global: { stubs: { SmartPlannerSubNav: true, SmartPlannerAttendanceGrid: true } } });
}

describe("smart planner attendance page without members", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("links a household manager to the members section", async () => {
    const w = mountAs(true);
    await flushPromises();
    const notice = w.find("[data-test=no-members]");
    expect(notice.text()).toContain(enUS.attendance["no-members"]);
    expect(notice.find("v-btn").attributes("to")).toBe("/household/smart-planner/settings#members");
  });

  it("tells other users to ask a household manager", async () => {
    const w = mountAs(false);
    await flushPromises();
    const notice = w.find("[data-test=no-members]");
    expect(notice.text()).toContain(enUS.attendance["no-members-ask-manager"]);
    expect(notice.find("v-btn").exists()).toBe(false);
  });
});
