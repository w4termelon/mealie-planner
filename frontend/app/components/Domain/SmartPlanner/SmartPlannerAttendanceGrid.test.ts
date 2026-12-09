import { mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it } from "vitest";
import SmartPlannerAttendanceGrid from "./SmartPlannerAttendanceGrid.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";

describe("SmartPlannerAttendanceGrid", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("emits one row per member and weekday, defaulting to home", async () => {
    const members = [{ id: "m1", name: "Ann" }, { id: "m2", name: "Bob", active: false }];
    const pattern = [{ memberId: "m2", weekday: 2, home: false }];
    const w = mount(SmartPlannerAttendanceGrid, { props: { members, pattern },
      global: {
        stubs: {
          "v-checkbox-btn": {
            props: ["modelValue"],
            emits: ["update:modelValue"],
            template: `<input type="checkbox" :checked="modelValue" @change="$emit('update:modelValue', $event.target.checked)">`,
          },
        },
      },
    });
    await w.find("[data-test=attendance-m1-0]").setValue(false);
    await w.find("[data-test=attendance-save]").trigger("click");

    expect(w.findAll("[data-test=inactive-chip]")).toHaveLength(1);
    const payload = w.emitted("save")![0]![0] as { memberId: string; weekday: number; home: boolean }[];
    expect(payload).toHaveLength(14);
    expect(payload.find(r => r.memberId === "m1" && r.weekday === 0)!.home).toBe(false);
    expect(payload.find(r => r.memberId === "m1" && r.weekday === 1)!.home).toBe(true);
    expect(payload.find(r => r.memberId === "m2" && r.weekday === 2)!.home).toBe(false);
  });
});
