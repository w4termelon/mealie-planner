<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <div class="d-flex flex-wrap align-center ga-2 mb-4">
      <h1 class="text-h5">
        {{ $t("smart-planner.find.title") }}
      </h1>
      <v-spacer />
      <v-btn variant="text" :to="planLink(date)">
        {{ $t("smart-planner.find.back-to-plan") }}
      </v-btn>
    </div>

    <v-alert v-if="addedDate" type="success" variant="tonal" class="mb-4" data-test="added-notice">
      {{ $t("smart-planner.find.added", { date: dayLabel(addedDate, locale) }) }}
      <nuxt-link :to="planLink(addedDate)">
        {{ $t("smart-planner.find.back-to-plan") }}
      </nuxt-link>
    </v-alert>

    <SmartPlannerFilterPanel :filters="filters" />
    <v-text-field v-model="date" type="date" :label="$t('smart-planner.find.date')" class="mt-4" style="max-width: 220px" />

    <v-row class="mt-2">
      <v-col v-for="recipe in results" :key="recipe.id" cols="12" sm="6" md="4">
        <RecipeCard :name="recipe.name" :slug="recipe.slug" :recipe-id="recipe.id" :image="recipe.image ?? undefined">
          <template #actions>
            <v-card-actions>
              <v-btn
                size="small"
                color="primary"
                :disabled="!date"
                :loading="addingId === recipe.id"
                @click.prevent.stop="add(recipe.id)"
              >
                {{ $t("smart-planner.find.add", { date: date ? dayLabel(date, locale) : "" }) }}
              </v-btn>
            </v-card-actions>
          </template>
        </RecipeCard>
      </v-col>
    </v-row>
    <v-alert v-if="!results.length && !loading" type="info" variant="tonal">
      {{ $t("smart-planner.find.no-results") }}
    </v-alert>
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import RecipeCard from "~/components/Domain/Recipe/RecipeCard.vue";
import SmartPlannerFilterPanel from "~/components/Domain/SmartPlanner/SmartPlannerFilterPanel.vue";
import { addDays, dayLabel, localDate } from "~/components/Domain/SmartPlanner/date-utils";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import { useSmartPlannerFilters } from "~/composables/use-smart-planner-filters";
import type { RecipeSummary } from "~/lib/api/types/smart-planner";

definePageMeta({
  middleware: ["auth"],
});

const api = useUserApi();
const i18n = useI18n();
const { locale } = i18n;
useSeoMeta({ title: i18n.t("smart-planner.find.title") });

const filters = useSmartPlannerFilters();
const results = ref<RecipeSummary[]>([]);
const loading = ref(false);
const date = ref(localDate(addDays(new Date(), 1)));
const addingId = ref<string | null>(null);
const addedDate = ref("");

const planLink = (d: string) => ({ path: "/household/smart-planner", query: d ? { date: d } : {} });

let latestRequest = 0;
async function search() {
  const request = ++latestRequest;
  loading.value = true;
  const { data } = await api.smartPlanner.searchRecipes(filters.toRequest());
  if (request !== latestRequest) return; // a newer search owns the list and the loading state
  results.value = data ?? [];
  loading.value = false;
}

async function add(recipeId: string) {
  addingId.value = recipeId;
  const { error } = await api.smartPlanner.patchDay(date.value, { recipeId, locked: true });
  addingId.value = null;
  if (error) {
    alert.error(i18n.t("smart-planner.error"));
    return;
  }
  addedDate.value = date.value;
  alert.success(i18n.t("smart-planner.find.added", { date: dayLabel(date.value, locale.value) }));
}

watch(() => filters.toRequest(), search, { immediate: true });
</script>
