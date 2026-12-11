<template>
  <div>
    <div v-for="group in groups" :key="group.dimension" :data-test="`filter-group-${group.dimension}`" class="mb-2">
      <div class="text-subtitle-2">
        {{ group.label }}
      </div>
      <div class="d-flex flex-wrap ga-2">
        <v-chip
          v-for="chip in group.chips"
          :key="chip.value"
          :data-test="`filter-chip-${group.dimension}-${chip.value}`"
          :color="filters.selected.value[group.dimension].includes(chip.value) ? 'primary' : undefined"
          :variant="filters.selected.value[group.dimension].includes(chip.value) ? 'flat' : 'outlined'"
          @click="filters.toggle(group.dimension, chip.value)"
        >
          {{ chip.title }}
        </v-chip>
      </div>
    </div>
    <v-switch v-model="favoritesOnly" color="primary" :label="$t('smart-planner.filters.favorites-only')" hide-details />
  </div>
</template>

<script setup lang="ts">
import { useUserApi } from "~/composables/api";
import type { FilterDimension, SmartPlannerFilters } from "~/composables/use-smart-planner-filters";

const props = defineProps<{ filters: SmartPlannerFilters }>();
// the filter state is owned by the parent; v-model on this ref is the parent's ref, not a prop mutation
const favoritesOnly = props.filters.favoritesOnly;

const api = useUserApi();
const i18n = useI18n();

const EFFORTS = ["fast", "normal", "elaborate"] as const;
const TAG_DIMENSIONS = ["cuisine", "mood", "flavor"] as const;

const tagChips = ref<Record<(typeof TAG_DIMENSIONS)[number], { value: string; title: string }[]>>({
  cuisine: [],
  mood: [],
  flavor: [],
});

onMounted(async () => {
  const [dims, tags] = await Promise.all([api.smartPlanner.getTagDimensions(), api.tags.getAll(1, -1)]);
  const names = new Map((tags.data?.items ?? []).map(t => [t.id, t.name]));
  for (const dim of TAG_DIMENSIONS) {
    tagChips.value[dim] = (dims.data ?? [])
      .filter(d => d.dimension === dim && names.has(d.tagId))
      .map(d => ({ value: d.tagId, title: names.get(d.tagId)! }));
  }
});

const groups = computed(() => [
  ...TAG_DIMENSIONS.map(dimension => ({
    dimension: dimension as FilterDimension,
    label: i18n.t(`smart-planner.filters.${dimension}`),
    chips: tagChips.value[dimension],
  })),
  {
    dimension: "effort" as FilterDimension,
    label: i18n.t("smart-planner.filters.effort"),
    chips: EFFORTS.map(e => ({ value: e, title: i18n.t(`smart-planner.filters.effort-${e}`) })),
  },
].filter(g => g.chips.length));
</script>
