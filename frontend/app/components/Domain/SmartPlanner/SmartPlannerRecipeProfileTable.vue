<template>
  <div>
    <v-table density="compact" data-test="profile-table">
      <thead>
        <tr>
          <th>{{ $t("smart-planner.settings.recipe") }}</th>
          <th>{{ $t("smart-planner.settings.keeps-days") }}</th>
          <th>{{ $t("smart-planner.settings.batch-friendly") }}</th>
          <th>{{ $t("smart-planner.settings.effort-override") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.recipeId" :data-test="`profile-${row.recipeId}`">
          <td>
            {{ row.name }}
            <v-chip v-if="row.missingServings" size="x-small" color="warning" class="ml-2" data-test="missing-servings">
              {{ $t("smart-planner.missing-servings") }}
            </v-chip>
          </td>
          <td style="width: 120px">
            <v-text-field
              v-model.number="row.keepsDays"
              type="number"
              min="0"
              :error="!validDays(row.keepsDays)"
              density="compact"
              hide-details
              @update:model-value="row.dirty = true"
            />
          </td>
          <td>
            <v-checkbox-btn v-model="row.batchFriendly" color="primary" @update:model-value="row.dirty = true" />
          </td>
          <td style="width: 180px">
            <v-select v-model="row.effort" :items="effortItems" density="compact" hide-details @update:model-value="row.dirty = true" />
          </td>
        </tr>
      </tbody>
    </v-table>
    <v-btn class="mt-4" color="primary" data-test="profiles-save" :disabled="rows.some(r => r.dirty && !validDays(r.keepsDays))" @click="save">
      {{ $t("smart-planner.save") }}
    </v-btn>
  </div>
</template>

<script setup lang="ts">
import type { PlannerRecipeProfileCreate, PlannerRecipeProfileOut } from "~/lib/api/types/smart-planner";

type EffortChoice = "auto" | "fast" | "normal" | "elaborate";

const props = defineProps<{
  recipes: { id: string; name: string; recipeServings?: number | null }[];
  profiles: PlannerRecipeProfileOut[];
}>();
const emit = defineEmits<{ save: [profiles: PlannerRecipeProfileCreate[]] }>();

const { t } = useI18n();
const effortItems = computed(() =>
  (["auto", "fast", "normal", "elaborate"] as const).map(value => ({
    value,
    title: value === "auto" ? t("smart-planner.settings.effort-auto") : t(`smart-planner.filters.effort-${value}`),
  })),
);

interface Row {
  recipeId: string;
  name: string;
  missingServings: boolean;
  keepsDays: number;
  batchFriendly: boolean;
  effort: EffortChoice;
  dirty: boolean;
}

const rows = ref<Row[]>([]);
watchEffect(() => {
  const stored = new Map(props.profiles.map(p => [p.recipeId, p]));
  rows.value = props.recipes.map((r) => {
    const p = stored.get(r.id);
    return {
      recipeId: r.id,
      name: r.name,
      missingServings: !r.recipeServings,
      keepsDays: p?.keepsDays ?? 3,
      batchFriendly: p?.batchFriendly ?? true,
      effort: p?.effortOverride ?? "auto",
      dirty: false,
    };
  });
});

const validDays = (v: unknown) => typeof v === "number" && Number.isInteger(v) && v >= 0;

function save() {
  emit("save", rows.value.filter(r => r.dirty).map(r => ({
    recipeId: r.recipeId,
    keepsDays: r.keepsDays,
    batchFriendly: r.batchFriendly,
    effortOverride: r.effort === "auto" ? null : r.effort,
  })));
}
</script>
