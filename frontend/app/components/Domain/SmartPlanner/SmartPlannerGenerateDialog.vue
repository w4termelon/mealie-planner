<template>
  <v-dialog :model-value="modelValue" max-width="480" @update:model-value="emit('update:modelValue', $event)">
    <v-card>
      <v-card-title>{{ $t("smart-planner.generate-dialog.title") }}</v-card-title>
      <v-card-text>
        <v-text-field
          v-model="start"
          type="date"
          :min="today"
          :error="start < today"
          :label="$t('smart-planner.generate-dialog.start')"
        />
        <div class="d-flex ga-2">
          <v-select v-model="count" :items="COUNTS" :label="$t('smart-planner.generate-dialog.length')" />
          <v-select v-model="unit" :items="units" />
        </div>
        <div class="text-caption">
          {{ $t("smart-planner.generate-dialog.range", { from: start, to: end }) }}
        </div>
        <div class="text-caption">
          {{ $t("smart-planner.generate-dialog.replace-hint") }}
        </div>
      </v-card-text>
      <v-card-actions class="justify-end">
        <v-btn color="primary" :loading="saving" :disabled="!start || start < today" @click="submit">
          {{ $t("smart-planner.generate-dialog.submit") }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { addDays, localDate, rangeEnd } from "./date-utils";

defineProps<{ modelValue: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: boolean]; "generated": [start: string] }>();

const api = useUserApi();
const i18n = useI18n();

const COUNTS = Array.from({ length: 12 }, (_, i) => i + 1);

const today = localDate(new Date()); // past days are never re-planned
const start = ref(localDate(addDays(new Date(), 1)));
const count = ref(2);
const unit = ref<"weeks" | "months">("weeks");
const saving = ref(false);

const units = computed(() => [
  { title: i18n.t("smart-planner.generate-dialog.weeks"), value: "weeks" },
  { title: i18n.t("smart-planner.generate-dialog.months"), value: "months" },
]);
const end = computed(() => (start.value ? rangeEnd(start.value, count.value, unit.value) : ""));

async function submit() {
  saving.value = true;
  const { error } = await api.smartPlanner.generate({ from: start.value, to: end.value });
  saving.value = false;
  if (error) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  emit("generated", start.value);
  emit("update:modelValue", false);
}
</script>
