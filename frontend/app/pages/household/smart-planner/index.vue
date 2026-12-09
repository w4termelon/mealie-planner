<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <div class="d-flex flex-wrap align-center ga-2 mb-4">
      <h1 class="text-h5">
        {{ $t("smart-planner.title") }}
      </h1>
      <v-spacer />
      <v-btn-toggle v-model="view" mandatory density="compact" variant="outlined">
        <v-btn value="week">
          {{ $t("smart-planner.view-week") }}
        </v-btn>
        <v-btn value="month">
          {{ $t("smart-planner.view-month") }}
        </v-btn>
      </v-btn-toggle>
      <v-btn color="primary" @click="generateOpen = true">
        {{ $t("smart-planner.generate") }}
      </v-btn>
      <v-btn :disabled="shuffleFrom > to" @click="shuffleOpen = true">
        {{ $t("smart-planner.shuffle") }}
      </v-btn>
      <v-btn @click="moodOpen = true">
        {{ $t("smart-planner.mood") }}
      </v-btn>
    </div>

    <div class="d-flex align-center mb-2">
      <v-btn icon variant="text" :aria-label="$t('smart-planner.previous')" @click="move(-1)">
        <v-icon>{{ icons.chevronLeft }}</v-icon>
      </v-btn>
      <v-btn variant="text" @click="anchor = new Date()">
        {{ $t("smart-planner.today") }}
      </v-btn>
      <v-btn icon variant="text" :aria-label="$t('smart-planner.next')" @click="move(1)">
        <v-icon>{{ icons.chevronRight }}</v-icon>
      </v-btn>
      <span class="text-subtitle-1 ml-2">{{ title }}</span>
    </div>

    <SmartPlannerCalendar v-if="days.length" :days="days" :from="from" :to="to" @select="selected = $event; dayOpen = true" />
    <v-alert v-else-if="!loading" type="info" variant="tonal">
      {{ $t("smart-planner.empty") }}
    </v-alert>

    <BaseDialog v-model="shuffleOpen" :loading="shuffling" :title="$t('smart-planner.shuffle')" can-confirm @confirm="shuffle">
      <v-card-text>{{ $t("smart-planner.shuffle-confirm") }}</v-card-text>
    </BaseDialog>
    <SmartPlannerDayDialog v-model="dayOpen" :day="selected" @changed="load" />
    <SmartPlannerGenerateDialog v-model="generateOpen" @generated="onGenerated" />
    <SmartPlannerMoodDialog v-model="moodOpen" :from="from" :to="to" @saved="load" />
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import SmartPlannerCalendar from "~/components/Domain/SmartPlanner/SmartPlannerCalendar.vue";
import SmartPlannerDayDialog from "~/components/Domain/SmartPlanner/SmartPlannerDayDialog.vue";
import SmartPlannerGenerateDialog from "~/components/Domain/SmartPlanner/SmartPlannerGenerateDialog.vue";
import SmartPlannerMoodDialog from "~/components/Domain/SmartPlanner/SmartPlannerMoodDialog.vue";
import { addDays, dateFromQuery, localDate, parseDate } from "~/components/Domain/SmartPlanner/date-utils";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { icons } from "~/lib/icons";
import type { PlanDayOut } from "~/lib/api/types/smart-planner";

definePageMeta({
  middleware: ["auth"],
});

const api = useUserApi();
const i18n = useI18n();
useSeoMeta({ title: i18n.t("smart-planner.title") });

const view = ref<"week" | "month">("week");
const anchor = ref(dateFromQuery(useRoute().query.date) ?? new Date());
const days = ref<PlanDayOut[]>([]);
const loading = ref(false);
const shuffling = ref(false);
const selected = ref<PlanDayOut | null>(null);
const dayOpen = ref(false);
const generateOpen = ref(false);
const shuffleOpen = ref(false);
const moodOpen = ref(false);

const range = computed(() => {
  const a = anchor.value;
  if (view.value === "month") {
    return [new Date(a.getFullYear(), a.getMonth(), 1), new Date(a.getFullYear(), a.getMonth() + 1, 0)] as const;
  }
  const monday = addDays(a, -((a.getDay() + 6) % 7));
  return [monday, addDays(monday, 6)] as const;
});
const from = computed(() => localDate(range.value[0]));
const to = computed(() => localDate(range.value[1]));
const title = computed(() =>
  view.value === "month"
    ? anchor.value.toLocaleDateString(i18n.locale.value, { month: "long", year: "numeric" })
    : `${from.value} - ${to.value}`,
);

function move(step: number) {
  const a = anchor.value;
  anchor.value = view.value === "month" ? new Date(a.getFullYear(), a.getMonth() + step, 1) : addDays(a, step * 7);
}

async function load() {
  loading.value = true;
  const { data, error } = await api.smartPlanner.getPlan(from.value, to.value);
  loading.value = false;
  if (error) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  days.value = [...(data ?? [])].sort((x, y) => x.date.localeCompare(y.date));
}

// jump to the generated range so the result is visible; reload only if the range did not change
async function onGenerated(start: string) {
  const before = from.value + to.value;
  anchor.value = parseDate(start);
  if (before === from.value + to.value) await load();
}

// past days are never re-planned (the server clamps too)
const shuffleFrom = computed(() => {
  const today = localDate(new Date());
  return from.value < today ? today : from.value;
});

async function shuffle() {
  shuffling.value = true;
  const { error } = await api.smartPlanner.shuffle({ from: shuffleFrom.value, to: to.value });
  shuffling.value = false;
  if (error) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  await load();
}

watch([from, to], load, { immediate: true });
</script>
