<template>
  <v-dialog :model-value="modelValue" max-width="520" @update:model-value="emit('update:modelValue', $event)">
    <v-card>
      <v-card-title>{{ $t("smart-planner.mood-dialog.title") }}</v-card-title>
      <v-card-text>
        <v-alert v-if="fallback" type="info" variant="tonal" class="mb-4" data-test="ai-fallback">
          {{ $t("smart-planner.mood-dialog.ai-fallback") }}
        </v-alert>
        <template v-if="periods.length">
          <div class="text-subtitle-2">
            {{ $t("smart-planner.mood-dialog.existing") }}
          </div>
          <v-list density="compact" class="mb-4">
            <v-list-item v-for="period in periods" :key="period.id" data-test="mood-period">
              <div class="d-flex align-center">
                <div>
                  <div>{{ dayLabel(period.dateFrom, locale) }} - {{ dayLabel(period.dateTo, locale) }}</div>
                  <div class="text-caption">
                    {{ describe(period) }}
                  </div>
                </div>
                <v-spacer />
                <v-btn
                  variant="text"
                  color="error"
                  size="small"
                  :data-test="`mood-delete-${period.id}`"
                  :disabled="saving"
                  @click="remove(period.id)"
                >
                  {{ $t("smart-planner.rules.delete") }}
                </v-btn>
              </div>
            </v-list-item>
          </v-list>
        </template>
        <div class="d-flex ga-2">
          <v-text-field
            v-model="dateFrom"
            data-test="mood-from"
            type="date"
            :label="$t('smart-planner.mood-dialog.date-from')"
          />
          <v-text-field
            v-model="dateTo"
            type="date"
            :min="dateFrom"
            :error="dateTo < dateFrom"
            :label="$t('smart-planner.mood-dialog.date-to')"
          />
        </div>
        <v-select
          v-model="moodTagIds"
          :items="moodTags"
          item-title="name"
          item-value="id"
          :label="$t('smart-planner.mood-dialog.tags')"
          multiple
          chips
        />
        <v-text-field v-model="aiPrompt" :label="$t('smart-planner.mood-dialog.ai-prompt')" />
      </v-card-text>
      <v-card-actions class="justify-end">
        <v-btn color="primary" :loading="saving" :disabled="!dateFrom || !dateTo || dateTo < dateFrom" @click="submit">
          {{ $t("smart-planner.mood-dialog.submit") }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { dayLabel, localDate } from "./date-utils";
import type { PlannerMoodPeriodOut } from "~/lib/api/types/smart-planner";

const props = defineProps<{ modelValue: boolean; from: string; to: string }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; "saved": [] }>();

const api = useUserApi();
const i18n = useI18n();
const { locale } = i18n;

const dateFrom = ref("");
const dateTo = ref("");
const moodTagIds = ref<string[]>([]);
const aiPrompt = ref("");
const saving = ref(false);
const fallback = ref(false);
const moodTags = ref<{ id: string; name: string }[]>([]);
const tagNames = ref(new Map<string, string>());
const periods = ref<PlannerMoodPeriodOut[]>([]);

// the existing periods that overlap the visible range
async function loadPeriods() {
  const { data } = await api.smartPlanner.getMoods();
  periods.value = (data ?? [])
    .filter(p => p.dateFrom <= props.to && p.dateTo >= props.from)
    .sort((x, y) => x.dateFrom.localeCompare(y.dateFrom));
}

function describe(period: PlannerMoodPeriodOut) {
  const tags = (period.moodTagIds ?? []).map(id => tagNames.value.get(id) ?? "?");
  return [...tags, period.aiPrompt].filter(Boolean).join(", ");
}

async function remove(id: string) {
  saving.value = true;
  const { error } = await api.smartPlanner.deleteMood(id);
  saving.value = false;
  if (error) alert.error(i18n.t("smart-planner.error"));
  else emit("saved");
  await loadPeriods();
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return;
    fallback.value = false;
    const today = localDate(new Date());
    dateFrom.value = props.from && props.from > today ? props.from : today; // the past is never re-planned
    dateTo.value = props.to && props.to >= dateFrom.value ? props.to : dateFrom.value;
    const [dims, tags] = await Promise.all([
      api.smartPlanner.getTagDimensions(),
      api.tags.getAll(1, -1),
      loadPeriods(),
    ]);
    const moodIds = new Set((dims.data ?? []).filter(d => d.dimension === "mood").map(d => d.tagId));
    const all = tags.data?.items ?? [];
    tagNames.value = new Map(all.map(t => [t.id!, t.name]));
    moodTags.value = all.filter(t => moodIds.has(t.id!)).map(t => ({ id: t.id!, name: t.name }));
  },
  { immediate: true },
);

async function submit() {
  saving.value = true;
  const { data, error } = await api.smartPlanner.createMood({
    dateFrom: dateFrom.value,
    dateTo: dateTo.value,
    moodTagIds: moodTagIds.value,
    aiPrompt: aiPrompt.value.trim() || null,
  });
  saving.value = false;
  if (error || !data) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  emit("saved");
  await loadPeriods();
  if (data.aiFallback) {
    fallback.value = true; // keep the dialog open so the notice is read
    return;
  }
  emit("update:modelValue", false);
}
</script>
