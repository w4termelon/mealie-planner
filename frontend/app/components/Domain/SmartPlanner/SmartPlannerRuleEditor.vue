<template>
  <div class="d-flex flex-wrap ga-3 align-center">
    <v-select
      v-model="preset"
      :items="presetItems"
      :label="$t('smart-planner.rules.preset')"
      hide-details
      style="max-width: 280px"
    />
    <v-select
      v-if="preset !== 'once'"
      v-model="weekday"
      :items="weekdayItems"
      :label="$t('smart-planner.rules.weekday')"
      hide-details
      style="max-width: 160px"
    />
    <v-text-field
      v-if="preset === 'everyNWeeks'"
      v-model.number="interval"
      type="number"
      min="1"
      :label="$t('smart-planner.rules.interval')"
      hide-details
      style="max-width: 120px"
    />
    <v-select
      v-if="preset === 'monthlyNth'"
      v-model="nth"
      :items="[1, 2, 3, 4]"
      :label="$t('smart-planner.rules.nth')"
      hide-details
      style="max-width: 120px"
    />
    <v-text-field
      v-if="preset === 'once'"
      v-model="onceDate"
      type="date"
      :label="$t('smart-planner.rules.date')"
      hide-details
      style="max-width: 200px"
    />
  </div>
</template>

<script setup lang="ts">
import { buildRrule, parseRrule, WEEKDAY_CODES } from "./rrule";
import type { RrulePreset, WeekdayCode } from "./rrule";

// `rrule` is read once, when the editor mounts: re-mount it (with a new key) to load another rule
const props = defineProps<{ rrule?: string; startDate?: string }>();
const emit = defineEmits<{ "update:rrule": [rrule: string]; "update:startDate": [date: string] }>();

const { t, locale } = useI18n();

const initial = props.rrule ? parseRrule(props.rrule) : null;
const preset = ref<RrulePreset>(initial?.preset ?? "weekly");
const weekday = ref<WeekdayCode>(initial?.weekday ?? "FR");
const interval = ref(initial?.interval ?? 2);
const nth = ref(initial?.nth ?? 1);
const onceDate = ref(props.startDate ?? "");

const presetItems = computed(() =>
  (["weekly", "everyNWeeks", "monthlyNth", "monthlyLast", "once"] as const).map(value => ({
    value,
    title: t(`smart-planner.rules.presets.${value}`),
  })),
);
const weekdayItems = computed(() =>
  WEEKDAY_CODES.map((value, d) => ({
    value,
    title: new Date(2024, 0, 1 + d).toLocaleDateString(locale.value, { weekday: "long" }),
  })),
);

watch(
  [preset, weekday, interval, nth],
  () => emit("update:rrule", buildRrule({ preset: preset.value, weekday: weekday.value, interval: interval.value, nth: nth.value })),
  // a rule no preset builds keeps its rrule until a preset is picked
  { immediate: !props.rrule || !!initial },
);
watch(() => props.startDate, (d) => {
  if (d && d !== onceDate.value) onceDate.value = d;
});
watch([preset, onceDate], () => {
  if (preset.value === "once" && onceDate.value) emit("update:startDate", onceDate.value);
});
</script>
