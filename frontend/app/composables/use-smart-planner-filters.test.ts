import { describe, expect, it } from "vitest";
import { useSmartPlannerFilters } from "./use-smart-planner-filters";

describe("useSmartPlannerFilters", () => {
  it("groups chips per dimension and builds the request", () => {
    const f = useSmartPlannerFilters();
    f.toggle("cuisine", "korean");
    f.toggle("cuisine", "japanese");
    f.toggle("flavor", "spicy");
    f.toggle("effort", "fast");
    expect(f.toRequest()).toEqual({
      cuisine: ["korean", "japanese"],
      mood: [],
      flavor: ["spicy"],
      efforts: ["fast"],
      favoritesOnly: false,
    });
    f.toggle("cuisine", "korean");
    expect(f.toRequest().cuisine).toEqual(["japanese"]);
  });

  it("clear resets chips and favorites", () => {
    const f = useSmartPlannerFilters();
    f.toggle("mood", "cozy");
    f.favoritesOnly.value = true;
    f.clear();
    expect(f.toRequest()).toEqual({ cuisine: [], mood: [], flavor: [], efforts: [], favoritesOnly: false });
  });

  it("clear keeps the same selection object when nothing is selected", () => {
    const f = useSmartPlannerFilters();
    const before = f.selected.value;
    f.clear();
    expect(f.selected.value).toBe(before);
  });
});
