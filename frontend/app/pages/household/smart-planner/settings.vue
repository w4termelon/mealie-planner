<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <h1 class="text-h5 mb-4">
      {{ $t("smart-planner.settings.title") }}
    </h1>

    <section v-if="canManage" class="mb-8" data-test="section-household">
      <h2 class="text-h6 mb-2">
        {{ $t("smart-planner.settings.household") }}
      </h2>
      <v-card v-if="settings">
        <v-card-text class="d-flex flex-column ga-3">
          <div class="d-flex flex-wrap ga-3">
            <v-text-field
              v-model.number="settings.defaultHorizonWeeks"
              type="number"
              min="1"
              :label="$t('smart-planner.settings.horizon-weeks')"
              hide-details
              style="max-width: 200px"
            />
            <v-text-field
              v-model.number="settings.varietyWindowDays"
              type="number"
              min="0"
              :label="$t('smart-planner.settings.variety-days')"
              hide-details
              style="max-width: 200px"
            />
            <v-text-field
              v-model.number="settings.maxBatchDays"
              type="number"
              min="1"
              :label="$t('smart-planner.settings.max-batch-days')"
              hide-details
              style="max-width: 200px"
            />
            <v-select
              v-model="settings.shoppingListId"
              :items="shoppingListItems"
              :label="$t('smart-planner.settings.shopping-list')"
              hide-details
              style="max-width: 260px"
              data-test="shopping-list-select"
            />
            <v-switch v-model="settings.aiMoodEnabled" color="primary" :label="$t('smart-planner.settings.ai-mood')" hide-details />
          </div>
          <div class="text-subtitle-2">
            {{ $t("smart-planner.settings.effort-by-weekday") }}
          </div>
          <div class="d-flex flex-wrap ga-3">
            <v-select
              v-for="(label, d) in weekdayLabels"
              :key="d"
              v-model="settings.effortByWeekday[String(d)]"
              :items="effortItems"
              multiple
              chips
              :label="label"
              hide-details
              style="min-width: 200px; max-width: 260px"
            />
          </div>
          <v-alert v-if="settingsError" type="error" variant="tonal" data-test="settings-error">
            {{ settingsError }}
          </v-alert>
        </v-card-text>
        <v-card-actions>
          <v-btn color="primary" @click="saveSettings">
            {{ $t("smart-planner.save") }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </section>

    <section v-if="canManage" id="members" class="mb-8" data-test="section-members">
      <h2 class="text-h6 mb-2">
        {{ $t("smart-planner.settings.members") }}
      </h2>
      <SmartPlannerMemberEditor
        v-for="member in members"
        :key="member.id"
        :member="member"
        :users="accountsFor(member.id)"
        :groups="tagGroups"
        :error="memberErrors[member.id]"
        @save="(m, prefs) => saveMember(member.id, m, prefs)"
        @delete="removeMember(member.id)"
      />
      <h3 class="text-subtitle-1 mb-2">
        {{ $t("smart-planner.settings.add-member") }}
      </h3>
      <SmartPlannerMemberEditor
        :key="newMemberKey"
        :member="null"
        :users="accountsFor(null)"
        :groups="tagGroups"
        :error="memberErrors.new"
        @save="(m, prefs) => saveMember(null, m, prefs)"
      />
    </section>

    <section v-if="canOrganize" class="mb-8" data-test="section-dimensions">
      <h2 class="text-h6 mb-2">
        {{ $t("smart-planner.settings.tag-dimensions") }}
      </h2>
      <p class="text-caption mb-2">
        {{ $t("smart-planner.settings.tag-dimensions-hint") }}
      </p>
      <v-table density="compact">
        <tbody>
          <tr v-for="tag in allTags" :key="tag.id">
            <td>{{ tag.name }}</td>
            <td style="width: 220px">
              <v-select v-model="dimensionByTag[tag.id]" :items="dimensionItems" density="compact" hide-details />
            </td>
          </tr>
        </tbody>
      </v-table>
      <v-alert v-if="dimensionError" type="error" variant="tonal" class="mt-2">
        {{ dimensionError }}
      </v-alert>
      <v-btn class="mt-4" color="primary" @click="saveDimensions">
        {{ $t("smart-planner.save") }}
      </v-btn>
    </section>

    <section v-if="canOrganize" class="mb-8" data-test="section-profiles">
      <h2 class="text-h6 mb-2">
        {{ $t("smart-planner.settings.recipe-profiles") }}
      </h2>
      <v-alert v-if="profileError" type="error" variant="tonal" class="mb-2">
        {{ profileError }}
      </v-alert>
      <SmartPlannerRecipeProfileTable :recipes="recipes" :profiles="profiles" @save="saveProfiles" />
    </section>
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerMemberEditor from "~/components/Domain/SmartPlanner/SmartPlannerMemberEditor.vue";
import SmartPlannerRecipeProfileTable from "~/components/Domain/SmartPlanner/SmartPlannerRecipeProfileTable.vue";
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import { apiErrorMessage } from "~/components/Domain/SmartPlanner/errors";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import type {
  PlannerHouseholdSettingsOut,
  PlannerMemberCreate,
  PlannerMemberDetail,
  PlannerPreferenceItem,
  PlannerRecipeProfileCreate,
  PlannerRecipeProfileOut,
  PlannerTagDimensionOut,
} from "~/lib/api/types/smart-planner";

definePageMeta({ middleware: ["auth"] });

type Dimension = PlannerTagDimensionOut["dimension"];
const DIMENSIONS: Dimension[] = ["cuisine", "mood", "flavor"];

const api = useUserApi();
const i18n = useI18n();
const auth = useMealieAuth();
useSeoMeta({ title: i18n.t("smart-planner.settings.title") });

const canManage = computed(() => !!auth.user.value?.canManageHousehold);
const canOrganize = computed(() => !!auth.user.value?.canOrganize);

const settings = ref<PlannerHouseholdSettingsOut | null>(null);
const members = ref<PlannerMemberDetail[]>([]);
const users = ref<{ id: string; name: string }[]>([]);
/** The household's accounts a member may link to: its own and those no other member has. */
function accountsFor(memberId: string | null) {
  const taken = new Set(members.value.filter(m => m.id !== memberId && m.userId).map(m => m.userId));
  return users.value.filter(u => !taken.has(u.id));
}
const allTags = ref<{ id: string; name: string }[]>([]);
const dimensionByTag = ref<Record<string, Dimension | null>>({});
const recipes = ref<{ id: string; name: string; recipeServings?: number | null }[]>([]);
const shoppingLists = ref<{ id: string; name: string }[]>([]);
const profiles = ref<PlannerRecipeProfileOut[]>([]);

const settingsError = ref("");
const dimensionError = ref("");
const profileError = ref("");
const memberErrors = ref<Record<string, string>>({});
const newMemberKey = ref(0);

const weekdayLabels = computed(() =>
  Array.from({ length: 7 }, (_, d) => new Date(2024, 0, 1 + d).toLocaleDateString(i18n.locale.value, { weekday: "long" })),
);
const effortItems = computed(() =>
  (["fast", "normal", "elaborate"] as const).map(value => ({ value, title: i18n.t(`smart-planner.filters.effort-${value}`) })),
);
const shoppingListItems = computed(() => [
  { value: null, title: i18n.t("smart-planner.settings.first-list") },
  ...shoppingLists.value.map(l => ({ value: l.id, title: l.name })),
]);
const dimensionItems = computed(() => [
  { value: null, title: i18n.t("smart-planner.settings.dimension-none") },
  ...DIMENSIONS.map(value => ({ value, title: i18n.t(`smart-planner.filters.${value}`) })),
]);

// tags that belong to a dimension, grouped for the member taste-preference editor
const tagGroups = computed(() =>
  DIMENSIONS.map(dimension => ({
    dimension,
    tags: allTags.value.filter(t => dimensionByTag.value[t.id] === dimension),
  })).filter(g => g.tags.length),
);

async function loadHousehold() {
  const [s, m, u, t, d, sl] = await Promise.all([
    api.smartPlanner.getSettings(),
    api.smartPlanner.getMembers(),
    api.households.fetchMembers(),
    api.tags.getAll(1, -1),
    api.smartPlanner.getTagDimensions(),
    api.shopping.lists.getAll(1, -1, { orderBy: "name", orderDirection: "asc" }),
  ]);
  settings.value = s.data;
  shoppingLists.value = (sl.data?.items ?? []).map(l => ({ id: l.id, name: l.name ?? "" }));
  members.value = m.data ?? [];
  users.value = (u.data?.items ?? []).map(x => ({ id: x.id, name: x.fullName || x.username }));
  allTags.value = (t.data?.items ?? []).map(x => ({ id: x.id, name: x.name }));
  dimensionByTag.value = Object.fromEntries((d.data ?? []).map(x => [x.tagId, x.dimension]));
}

async function loadOrganize() {
  const [t, d, r, p] = await Promise.all([
    api.tags.getAll(1, -1),
    api.smartPlanner.getTagDimensions(),
    api.recipes.getAll(1, -1, { orderBy: "name", orderDirection: "asc" }),
    api.smartPlanner.getRecipeProfiles(),
  ]);
  allTags.value = (t.data?.items ?? []).map(x => ({ id: x.id, name: x.name }));
  dimensionByTag.value = Object.fromEntries((d.data ?? []).map(x => [x.tagId, x.dimension]));
  recipes.value = (r.data?.items ?? []).map(x => ({ id: x.id ?? "", name: x.name ?? "", recipeServings: x.recipeServings }));
  profiles.value = p.data ?? [];
}

async function saveSettings() {
  if (!settings.value) return;
  settingsError.value = "";
  const { error } = await api.smartPlanner.putSettings(settings.value);
  if (error) {
    settingsError.value = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  alert.success(i18n.t("smart-planner.saved"));
}

async function saveMember(id: string | null, body: PlannerMemberCreate, prefs: PlannerPreferenceItem[]) {
  const key = id ?? "new";
  memberErrors.value[key] = "";
  const saved = id ? await api.smartPlanner.updateMember(id, body) : await api.smartPlanner.createMember(body);
  if (saved.error || !saved.data) {
    memberErrors.value[key] = apiErrorMessage(saved.error, i18n.t("smart-planner.error"));
    return;
  }
  const withPrefs = await api.smartPlanner.putMemberPreferences(saved.data.id, prefs);
  if (withPrefs.error) {
    memberErrors.value[key] = apiErrorMessage(withPrefs.error, i18n.t("smart-planner.error"));
    return;
  }
  if (!id) newMemberKey.value++;
  members.value = (await api.smartPlanner.getMembers()).data ?? [];
  alert.success(i18n.t("smart-planner.saved"));
}

async function removeMember(id: string) {
  const { error } = await api.smartPlanner.deleteMember(id);
  if (error) {
    memberErrors.value[id] = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  members.value = members.value.filter(m => m.id !== id);
}

async function saveDimensions() {
  dimensionError.value = "";
  const body = Object.entries(dimensionByTag.value)
    .filter((entry): entry is [string, Dimension] => !!entry[1])
    .map(([tagId, dimension]) => ({ tagId, dimension }));
  const { error } = await api.smartPlanner.putTagDimensions(body);
  if (error) {
    dimensionError.value = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  alert.success(i18n.t("smart-planner.saved"));
}

async function saveProfiles(body: PlannerRecipeProfileCreate[]) {
  profileError.value = "";
  if (!body.length) return;
  const { error } = await api.smartPlanner.putRecipeProfiles(body);
  if (error) {
    profileError.value = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  profiles.value = (await api.smartPlanner.getRecipeProfiles()).data ?? [];
  alert.success(i18n.t("smart-planner.saved"));
}

onMounted(async () => {
  if (canManage.value) await loadHousehold();
  if (canOrganize.value) await loadOrganize();
});
</script>
