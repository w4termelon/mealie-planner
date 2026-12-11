<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <h1 class="text-h5 mb-4">
      {{ $t("smart-planner.rules.title") }}
    </h1>

    <v-card ref="formCard" class="mb-6" data-test="rule-form">
      <v-card-title>{{ editingId ? $t("smart-planner.rules.edit-title") : $t("smart-planner.rules.add") }}</v-card-title>
      <v-card-text class="d-flex flex-column ga-3">
        <div class="d-flex flex-wrap ga-3">
          <v-select v-model="form.kind" :items="kindItems" :label="$t('smart-planner.rules.kind')" hide-details style="max-width: 200px" />
          <v-text-field v-model="form.label" :label="$t('smart-planner.rules.label')" hide-details style="max-width: 280px" />
        </div>
        <SmartPlannerRuleEditor
          :key="editingId ?? 'new'"
          v-model:rrule="form.rrule"
          v-model:start-date="form.startDate"
        />
        <div class="d-flex flex-wrap ga-3">
          <v-text-field v-model="form.startDate" type="date" :label="$t('smart-planner.rules.start-date')" hide-details style="max-width: 200px" />
          <v-text-field v-model="form.endDate" type="date" :label="$t('smart-planner.rules.end-date')" hide-details style="max-width: 200px" />
        </div>
        <v-alert v-if="formError" type="error" variant="tonal" data-test="rule-error">
          {{ formError }}
        </v-alert>
      </v-card-text>
      <v-card-actions>
        <v-btn color="primary" :loading="saving" data-test="rule-submit" @click="submit">
          {{ editingId ? $t("smart-planner.save") : $t("smart-planner.rules.add") }}
        </v-btn>
        <v-btn v-if="editingId" variant="text" data-test="rule-cancel" @click="cancelEdit">
          {{ $t("smart-planner.convenience.cancel") }}
        </v-btn>
      </v-card-actions>
    </v-card>

    <v-alert v-if="!rules.length" type="info" variant="tonal">
      {{ $t("smart-planner.rules.empty") }}
    </v-alert>
    <v-card v-for="rule in rules" :key="rule.id" class="mb-3" :variant="rule.id === editingId ? 'outlined' : undefined">
      <v-card-text class="d-flex flex-wrap align-center ga-3">
        <div>
          <div class="text-subtitle-1">
            {{ rule.label || $t(`smart-planner.rules.kinds.${rule.kind}`) }}
          </div>
          <div class="text-caption">
            {{ $t(`smart-planner.rules.kinds.${rule.kind}`) }} · {{ describeRrule(rule.rrule, $t, locale) }} · {{ rule.startDate }}<template v-if="rule.endDate">
              – {{ rule.endDate }}
            </template>
          </div>
          <ul v-if="previews[rule.id]" class="text-caption" :data-test="`preview-${rule.id}`">
            <li v-for="d in previews[rule.id]" :key="d">
              {{ dayLabel(d, locale) }}
            </li>
          </ul>
        </div>
        <v-spacer />
        <v-switch color="primary" :model-value="rule.active" :label="$t('smart-planner.rules.active')" hide-details @update:model-value="v => toggle(rule, !!v)" />
        <v-btn variant="text" :data-test="`edit-${rule.id}`" @click="edit(rule)">
          {{ $t("smart-planner.convenience.edit") }}
        </v-btn>
        <v-btn variant="text" @click="preview(rule.id)">
          {{ $t("smart-planner.rules.preview") }}
        </v-btn>
        <v-btn variant="text" color="error" @click="remove(rule.id)">
          {{ $t("smart-planner.rules.delete") }}
        </v-btn>
      </v-card-text>
    </v-card>
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerRuleEditor from "~/components/Domain/SmartPlanner/SmartPlannerRuleEditor.vue";
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import { dayLabel, localDate } from "~/components/Domain/SmartPlanner/date-utils";
import { apiErrorMessage } from "~/components/Domain/SmartPlanner/errors";
import { describeRrule } from "~/components/Domain/SmartPlanner/rrule";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import type { PlannerEatOutRuleCreate, PlannerEatOutRuleOut } from "~/lib/api/types/smart-planner";

definePageMeta({ middleware: ["auth"] });

const api = useUserApi();
const i18n = useI18n();
const { locale } = i18n;
useSeoMeta({ title: i18n.t("smart-planner.rules.title") });

const rules = ref<PlannerEatOutRuleOut[]>([]);
const previews = ref<Record<string, string[]>>({});
const saving = ref(false);
const formError = ref("");
const editingId = ref<string | null>(null);
const formCard = ref<{ $el: HTMLElement } | null>(null);

const emptyForm = (): PlannerEatOutRuleCreate => ({
  kind: "eat_out",
  rrule: "",
  startDate: localDate(new Date()),
  endDate: null,
  active: true,
  label: "",
});
const form = reactive(emptyForm());

const kindItems = computed(() =>
  (["eat_out", "takeout", "delivery"] as const).map(value => ({ value, title: i18n.t(`smart-planner.rules.kinds.${value}`) })),
);

async function load() {
  const { data } = await api.smartPlanner.getRules();
  rules.value = data ?? [];
}

async function submit() {
  saving.value = true;
  formError.value = "";
  const body = { ...form, endDate: form.endDate || null };
  const { error } = editingId.value
    ? await api.smartPlanner.updateRule(editingId.value, body)
    : await api.smartPlanner.createRule(body);
  saving.value = false;
  if (error) {
    formError.value = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  if (editingId.value) {
    if (previews.value[editingId.value]) await preview(editingId.value); // the shown dates follow the change
    cancelEdit();
  }
  else {
    Object.assign(form, { ...emptyForm(), rrule: form.rrule });
  }
  await load();
}

function edit(rule: PlannerEatOutRuleOut) {
  editingId.value = rule.id;
  formError.value = "";
  Object.assign(form, {
    kind: rule.kind,
    rrule: rule.rrule,
    startDate: rule.startDate,
    endDate: rule.endDate,
    active: rule.active,
    label: rule.label,
  });
  formCard.value?.$el?.scrollIntoView?.({ behavior: "smooth", block: "start" });
}

function cancelEdit() {
  editingId.value = null;
  formError.value = "";
  Object.assign(form, emptyForm());
}

async function toggle(rule: PlannerEatOutRuleOut, active: boolean) {
  const { error } = await api.smartPlanner.updateRule(rule.id, {
    kind: rule.kind,
    rrule: rule.rrule,
    startDate: rule.startDate,
    endDate: rule.endDate,
    label: rule.label,
    active,
  });
  if (error) alert.error(apiErrorMessage(error, i18n.t("smart-planner.error")));
  await load();
}

async function remove(id: string) {
  const { error } = await api.smartPlanner.deleteRule(id);
  if (error) alert.error(apiErrorMessage(error, i18n.t("smart-planner.error")));
  await load();
}

async function preview(id: string) {
  const { data, error } = await api.smartPlanner.previewRule(id, 5);
  if (error) {
    alert.error(apiErrorMessage(error, i18n.t("smart-planner.error")));
    return;
  }
  previews.value[id] = data ?? [];
}

onMounted(load);
</script>
