<template>
  <v-dialog :model-value="modelValue" max-width="520" @update:model-value="emit('update:modelValue', $event)">
    <v-card>
      <v-card-title>{{ $t("smart-planner.mood-dialog.title") }}</v-card-title>
      <v-card-text>
        <v-alert v-if="fallback" type="info" variant="tonal" class="mb-4" data-test="ai-fallback">
          {{ $t("smart-planner.mood-dialog.ai-fallback") }}
        </v-alert>
        <div class="d-flex ga-2">
          <v-text-field v-model="dateFrom" type="date" :label="$t('smart-planner.mood-dialog.date-from')" />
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
import { addDays, localDate } from "./date-utils";

const props = defineProps<{ modelValue: boolean; from: string; to: string }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; "saved": [] }>();

const api = useUserApi();
const i18n = useI18n();

const dateFrom = ref("");
const dateTo = ref("");
const moodTagIds = ref<string[]>([]);
const aiPrompt = ref("");
const saving = ref(false);
const fallback = ref(false);
const moodTags = ref<{ id: string; name: string }[]>([]);

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return;
    fallback.value = false;
    dateFrom.value = props.from || localDate(addDays(new Date(), 1));
    dateTo.value = props.to || dateFrom.value;
    const [dims, tags] = await Promise.all([api.smartPlanner.getTagDimensions(), api.tags.getAll(1, -1)]);
    const moodIds = new Set((dims.data ?? []).filter(d => d.dimension === "mood").map(d => d.tagId));
    moodTags.value = (tags.data?.items ?? []).filter(t => moodIds.has(t.id!)).map(t => ({ id: t.id!, name: t.name }));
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
  if (data.aiFallback) {
    fallback.value = true; // keep the dialog open so the notice is read
    return;
  }
  emit("update:modelValue", false);
}
</script>
