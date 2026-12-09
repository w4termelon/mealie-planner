<template>
  <v-dialog :model-value="modelValue" max-width="640" scrollable @update:model-value="emit('update:modelValue', $event)">
    <v-card v-if="day">
      <v-card-title>{{ dayLabel(day.date, locale) }} - {{ $t(`smart-planner.kind.${kindKey(day.kind)}`) }}</v-card-title>
      <v-card-text>
        <v-text-field v-model="note" :label="$t('smart-planner.day.note')" />
        <v-switch v-model="locked" :label="$t(locked ? 'smart-planner.day.lock' : 'smart-planner.day.unlock')" hide-details />

        <div class="text-subtitle-2 mt-4">
          {{ $t("smart-planner.day.set-kind") }}
        </div>
        <div class="d-flex flex-wrap ga-2 my-2">
          <v-btn v-for="kind in OVERRIDE_KINDS" :key="kind" size="small" :disabled="saving" @click="setKind(kind)">
            {{ $t(kind === "lazy" ? "smart-planner.day.lazy" : `smart-planner.kind.${kindKey(kind)}`) }}
          </v-btn>
          <v-btn size="small" variant="text" :disabled="saving" @click="resetKind">
            {{ $t("smart-planner.day.reset-kind") }}
          </v-btn>
        </div>

        <div class="text-subtitle-2 mt-4">
          {{ $t("smart-planner.day.swap-recipe") }}
        </div>
        <v-switch v-model="filters.favoritesOnly" :label="$t('smart-planner.filters.favorites-only')" hide-details @update:model-value="loadSuggestions" />
        <v-select
          v-model="filters.efforts"
          :items="EFFORTS.map(e => ({ title: $t(`smart-planner.filters.effort-${e}`), value: e }))"
          :label="$t('smart-planner.filters.effort')"
          multiple
          chips
          clearable
          hide-details
          @update:model-value="loadSuggestions"
        />
        <v-list>
          <v-list-item v-for="recipe in suggestions" :key="recipe.id" :title="recipe.name" @click="pick(recipe.id)" />
          <v-list-item v-if="!suggestions.length && !loading" :title="$t('smart-planner.day.suggestions-empty')" />
        </v-list>
      </v-card-text>
      <v-card-actions class="justify-end">
        <v-btn color="primary" :loading="saving" @click="save">
          {{ $t("smart-planner.day.save") }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { useUserApi } from "~/composables/api";
import { dayLabel } from "./date-utils";
import { alert } from "~/composables/use-toast";
import type { PlanDayOut, PlannerDayOverrideCreate, PlannerFilters, RecipeSummary } from "~/lib/api/types/smart-planner";

const props = defineProps<{ modelValue: boolean; day: PlanDayOut | null }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; "changed": [] }>();

const api = useUserApi();
const i18n = useI18n();
const { locale } = i18n;

const OVERRIDE_KINDS: PlannerDayOverrideCreate["kind"][] = ["lazy", "eat_out", "takeout", "cook"];
const EFFORTS = ["fast", "normal", "elaborate"] as const;

const note = ref("");
const locked = ref(false);
const saving = ref(false);
const loading = ref(false);
const suggestions = ref<RecipeSummary[]>([]);
const filters = reactive<PlannerFilters>({ efforts: [], favoritesOnly: false });

function kindKey(kind: string) {
  return kind.replace(/_(\w)/g, (_, c: string) => c.toUpperCase());
}

let latestRequest = 0;
async function loadSuggestions() {
  if (!props.day) return;
  const request = ++latestRequest;
  loading.value = true;
  const { data } = await api.smartPlanner.suggestions(props.day.date, filters);
  if (request !== latestRequest) return; // a newer request owns the list and the loading state
  suggestions.value = data ?? [];
  loading.value = false;
}

watch(
  () => [props.modelValue, props.day?.date] as const,
  ([open, date], [, prevDate]) => {
    if (!open || !props.day) return;
    if (date !== prevDate) {
      filters.efforts = [];
      filters.favoritesOnly = false;
    }
    note.value = props.day.note;
    locked.value = props.day.locked;
    loadSuggestions();
  },
  { immediate: true },
);

/** Runs a planner call, reports failures and closes the dialog on success. */
async function run(call: () => Promise<{ error: unknown }>) {
  saving.value = true;
  const { error } = await call();
  saving.value = false;
  if (error) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  emit("changed");
  emit("update:modelValue", false);
}

const save = () => run(() => api.smartPlanner.patchDay(props.day!.date, { locked: locked.value, note: note.value }));
const pick = (recipeId: string) => run(() => api.smartPlanner.patchDay(props.day!.date, { recipeId, locked: true }));
const setKind = (kind: PlannerDayOverrideCreate["kind"]) =>
  run(() => api.smartPlanner.createOverride({ date: props.day!.date, kind, note: note.value }));
const resetKind = () => run(() => api.smartPlanner.deleteOverride(props.day!.date));
</script>
