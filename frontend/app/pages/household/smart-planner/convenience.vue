<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <h1 class="text-h5 mb-4">
      {{ $t("smart-planner.convenience.title") }}
    </h1>

    <v-card class="mb-6" data-test="convenience-form">
      <v-card-title>{{ $t("smart-planner.convenience.add") }}</v-card-title>
      <v-card-text class="d-flex flex-wrap ga-3">
        <v-text-field v-model="draft.name" :label="$t('smart-planner.convenience.name')" hide-details style="max-width: 220px" />
        <v-text-field v-model="draft.brand" :label="$t('smart-planner.convenience.brand')" hide-details style="max-width: 200px" />
        <v-text-field
          v-model.number="draft.feeds"
          type="number"
          min="1"
          :label="$t('smart-planner.convenience.feeds')"
          hide-details
          style="max-width: 120px"
        />
        <v-text-field
          v-model.number="draft.stock"
          type="number"
          min="0"
          :label="$t('smart-planner.convenience.stock')"
          hide-details
          style="max-width: 120px"
        />
        <v-text-field
          v-model.number="draft.minStock"
          type="number"
          min="0"
          :label="$t('smart-planner.convenience.min-stock')"
          hide-details
          style="max-width: 140px"
        />
      </v-card-text>
      <v-alert v-if="error" type="error" variant="tonal" class="ma-4 mt-0" data-test="convenience-error">
        {{ error }}
      </v-alert>
      <v-card-actions>
        <v-btn color="primary" :disabled="!draft.name" @click="create">
          {{ $t("smart-planner.convenience.add") }}
        </v-btn>
      </v-card-actions>
    </v-card>

    <v-alert v-if="!items.length" type="info" variant="tonal">
      {{ $t("smart-planner.convenience.empty") }}
    </v-alert>
    <v-card v-for="item in items" :key="item.id" class="mb-3">
      <v-card-text class="d-flex flex-wrap align-center ga-3">
        <div>
          <div class="text-subtitle-1">
            {{ item.name }}<span v-if="item.brand" class="text-medium-emphasis"> · {{ item.brand }}</span>
          </div>
          <div class="text-caption">
            {{ $t("smart-planner.convenience.feeds-info", { count: item.feeds }) }} ·
            {{ $t("smart-planner.convenience.min-info", { count: item.minStock }) }}
          </div>
        </div>
        <v-spacer />
        <v-btn
          icon
          variant="outlined"
          size="small"
          :aria-label="$t('smart-planner.convenience.decrease')"
          :disabled="item.stock <= 0"
          @click="adjust(item.id, -1)"
        >
          <v-icon>{{ icons.minus }}</v-icon>
        </v-btn>
        <span class="text-h6" :data-test="`stock-${item.id}`">{{ item.stock }}</span>
        <v-btn icon variant="outlined" size="small" :aria-label="$t('smart-planner.convenience.increase')" @click="adjust(item.id, 1)">
          <v-icon>{{ icons.create }}</v-icon>
        </v-btn>
        <v-btn variant="text" color="error" @click="remove(item.id)">
          {{ $t("smart-planner.rules.delete") }}
        </v-btn>
      </v-card-text>
    </v-card>
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import { apiErrorMessage } from "~/components/Domain/SmartPlanner/errors";
import { useUserApi } from "~/composables/api";
import { icons } from "~/lib/icons";
import { alert } from "~/composables/use-toast";
import type { PlannerConvenienceItemOut } from "~/lib/api/types/smart-planner";

definePageMeta({ middleware: ["auth"] });

const api = useUserApi();
const i18n = useI18n();
useSeoMeta({ title: i18n.t("smart-planner.convenience.title") });

const items = ref<PlannerConvenienceItemOut[]>([]);
const error = ref("");
const emptyDraft = () => ({ name: "", brand: "", feeds: 2, stock: 0, minStock: 1 });
const draft = reactive(emptyDraft());

async function load() {
  const { data } = await api.smartPlanner.getConvenience();
  items.value = data ?? [];
}

async function create() {
  error.value = "";
  const { error: err } = await api.smartPlanner.createConvenience({ ...draft });
  if (err) {
    error.value = apiErrorMessage(err, i18n.t("smart-planner.error"));
    return;
  }
  Object.assign(draft, emptyDraft());
  await load();
}

async function adjust(id: string, delta: number) {
  const { error: err } = await api.smartPlanner.adjustConvenience(id, { delta });
  if (err) alert.error(apiErrorMessage(err, i18n.t("smart-planner.error")));
  await load();
}

async function remove(id: string) {
  const { error: err } = await api.smartPlanner.deleteConvenience(id);
  if (err) alert.error(apiErrorMessage(err, i18n.t("smart-planner.error")));
  await load();
}

onMounted(load);
</script>
