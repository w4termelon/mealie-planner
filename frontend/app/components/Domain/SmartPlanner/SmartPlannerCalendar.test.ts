import { mount } from "@vue/test-utils";
import { beforeAll, describe, expect, it } from "vitest";
import SmartPlannerCalendar from "./SmartPlannerCalendar.vue";
import RecipeCardImage from "~/components/Domain/Recipe/RecipeCardImage.vue";
import { i18n } from "~/tests/setup";
import enUS from "~/lang/messages/smart-planner/en-US.json";
import type { PlanDayOut } from "~/lib/api/types/smart-planner";

function day(date: string, overrides: Partial<PlanDayOut> = {}): PlanDayOut {
  return {
    groupId: "g",
    householdId: "h",
    date,
    kind: "cook",
    recipeId: null,
    cookedOn: null,
    portions: 4,
    recipeScale: null,
    convenienceItemId: null,
    convenienceUnits: 0,
    consumed: false,
    locked: false,
    source: "generated",
    mealplanEntryId: null,
    seed: 1,
    flags: [],
    id: date,
    recipe: null,
    note: "",
    membersHome: [],
    convenienceItemName: null,
    label: "",
    ...overrides,
  };
}

const sampleWeek: PlanDayOut[] = [
  day("2026-12-07", { locked: true, recipe: { name: "Lasagne" } as PlanDayOut["recipe"] }),
  day("2026-12-08", { kind: "leftovers" }),
  day("2026-12-09", { kind: "delivery" }),
  day("2026-12-10"),
  day("2026-12-11", { kind: "takeout" }),
  day("2026-12-12"),
  day("2026-12-13", { kind: "nobody_home" }),
];

describe("SmartPlannerCalendar", () => {
  beforeAll(() => {
    i18n.global.mergeLocaleMessage("en-US", { "smart-planner": enUS });
  });

  it("renders one cell per day with kind label, recipe name, portions and lock icon", () => {
    const w = mount(SmartPlannerCalendar, { props: { days: sampleWeek } });
    expect(w.findAll("[data-test=planner-day]")).toHaveLength(7);
    expect(w.find("[data-test=planner-day-2026-12-11]").text()).toContain("Takeout");
    expect(w.find("[data-test=planner-day-2026-12-09]").text()).toContain("Delivery");
    expect(w.find("[data-test=planner-day-2026-12-07]").text()).toContain("Lasagne");
    expect(w.find("[data-test=planner-day-2026-12-07]").text()).toContain("4 portions");
    expect(w.find("[data-test=planner-day-2026-12-07] [data-test=lock-icon]").exists()).toBe(true);
    expect(w.find("[data-test=planner-day-2026-12-08] [data-test=lock-icon]").exists()).toBe(false);
  });

  it("shows a warning chip for a day flagged missing_servings", () => {
    const days = [day("2026-12-07", { flags: ["missing_servings"] }), day("2026-12-08")];
    const w = mount(SmartPlannerCalendar, { props: { days } });
    expect(w.find("[data-test=planner-day-2026-12-07] [data-test=missing-servings]").text()).toContain("No servings set");
    expect(w.find("[data-test=planner-day-2026-12-08] [data-test=missing-servings]").exists()).toBe(false);
  });

  it("emits select with the day when a cell is clicked", async () => {
    const w = mount(SmartPlannerCalendar, { props: { days: sampleWeek } });
    await w.find("[data-test=planner-day-2026-12-09]").trigger("click");
    expect(w.emitted("select")?.[0]).toEqual([sampleWeek[2]]);
  });
  it("renders a placeholder for unplanned dates and keeps later days in their weekday column", () => {
    // Mon 7 and Wed 9 planned, Tue 8 missing
    const days = [day("2026-12-07"), day("2026-12-09")];
    const w = mount(SmartPlannerCalendar, { props: { days, from: "2026-12-07", to: "2026-12-09" } });
    const cells = w.findAll(".planner-grid > *");
    expect(w.findAll("[data-test=planner-day-empty]")).toHaveLength(1);
    expect(w.find("[data-test=planner-day-empty]").text()).toContain("Not planned");
    // no leading pad (Monday start); the Wednesday cell is third, i.e. the Wednesday column
    expect(cells).toHaveLength(3);
    expect(cells[2]!.find("[data-test=planner-day-2026-12-09]").exists()).toBe(true);
  });

  it("shows the recipe photo, who is home, the convenience item and the eat-out label", () => {
    const recipe = { id: "r1", name: "Lasagne", image: "abc" } as PlanDayOut["recipe"];
    const days = [
      day("2026-12-07", { recipe, membersHome: ["Anna", "ben"] }),
      day("2026-12-08", { kind: "convenience", convenienceItemName: "Frosta" }),
      day("2026-12-09", { kind: "convenience" }),
      day("2026-12-11", { kind: "takeout", label: "Pizza" }),
    ];
    const w = mount(SmartPlannerCalendar, { props: { days }, global: { stubs: { RecipeCardImage: true } } });
    const thumbs = w.findAllComponents(RecipeCardImage);
    expect(thumbs).toHaveLength(1);
    expect(thumbs[0]!.props("recipeId")).toBe("r1");
    expect(w.find("[data-test=planner-day-2026-12-07] [data-test=members-home]").text()).toBe("A B");
    expect(w.find("[data-test=planner-day-2026-12-08]").text()).toContain("Frosta");
    expect(w.find("[data-test=planner-day-2026-12-09]").text()).toContain("Buy convenience food");
    expect(w.find("[data-test=planner-day-2026-12-11]").text()).toContain("Pizza");
  });

  it("pads before a range that starts mid-week", () => {
    const w = mount(SmartPlannerCalendar, { props: { days: [], from: "2026-12-09", to: "2026-12-10" } });
    expect(w.findAll(".planner-pad")).toHaveLength(2);
  });
});
