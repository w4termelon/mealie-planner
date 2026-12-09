import type { PlannerFilters } from "~/lib/api/types/smart-planner";

export type FilterDimension = "cuisine" | "mood" | "flavor" | "effort";

const emptySelection = (): Record<FilterDimension, string[]> => ({ cuisine: [], mood: [], flavor: [], effort: [] });

/** Chip selection for the Smart Planner filters: OR within a dimension, AND across dimensions (applied by the API). */
export function useSmartPlannerFilters() {
  const selected = ref(emptySelection());
  const favoritesOnly = ref(false);

  function toggle(dimension: FilterDimension, value: string) {
    const current = selected.value[dimension];
    selected.value[dimension] = current.includes(value) ? current.filter(v => v !== value) : [...current, value];
  }

  function clear() {
    // no-op when nothing is set, so watchers on toRequest() do not fire needlessly
    if (!favoritesOnly.value && Object.values(selected.value).every(v => !v.length)) return;
    selected.value = emptySelection();
    favoritesOnly.value = false;
  }

  function toRequest(): PlannerFilters {
    const { cuisine, mood, flavor, effort } = selected.value;
    return {
      cuisine: [...cuisine],
      mood: [...mood],
      flavor: [...flavor],
      efforts: [...effort] as NonNullable<PlannerFilters["efforts"]>,
      favoritesOnly: favoritesOnly.value,
    };
  }

  return { selected, favoritesOnly, toggle, clear, toRequest };
}

export type SmartPlannerFilters = ReturnType<typeof useSmartPlannerFilters>;
