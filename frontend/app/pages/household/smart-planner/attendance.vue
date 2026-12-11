<template>
  <v-container class="lg-container">
    <SmartPlannerSubNav />
    <h1 class="text-h5 mb-4">
      {{ $t("smart-planner.attendance.title") }}
    </h1>

    <v-alert v-if="!members.length" type="info" variant="tonal" class="mb-4" data-test="no-members">
      <template v-if="canManage">
        {{ $t("smart-planner.attendance.no-members") }}
        <div class="mt-3">
          <v-btn color="primary" variant="flat" to="/household/smart-planner/settings#members">
            {{ $t("smart-planner.attendance.add-members") }}
          </v-btn>
        </div>
      </template>
      <template v-else>
        {{ $t("smart-planner.attendance.no-members-ask-manager") }}
      </template>
    </v-alert>
    <SmartPlannerAttendanceGrid v-else :members="members" :pattern="pattern" @save="savePattern" />

    <h2 class="text-h6 mt-8 mb-2">
      {{ $t("smart-planner.attendance.exceptions") }}
    </h2>
    <v-card class="mb-4" data-test="exception-form">
      <v-card-text class="d-flex flex-wrap ga-3 align-center">
        <v-select v-model="draft.memberId" :items="memberItems" :label="$t('smart-planner.attendance.member')" hide-details style="max-width: 220px" />
        <v-text-field v-model="draft.dateFrom" type="date" :label="$t('smart-planner.attendance.date-from')" hide-details style="max-width: 190px" />
        <v-text-field v-model="draft.dateTo" type="date" :label="$t('smart-planner.attendance.date-to')" hide-details style="max-width: 190px" />
        <v-switch v-model="draft.home" color="primary" :label="$t('smart-planner.attendance.home')" hide-details />
        <v-btn color="primary" :disabled="!draft.memberId || !draft.dateFrom || !draft.dateTo" @click="addException">
          {{ $t("smart-planner.attendance.add-exception") }}
        </v-btn>
      </v-card-text>
      <v-alert v-if="exceptionError" type="error" variant="tonal" class="ma-4 mt-0" data-test="exception-error">
        {{ exceptionError }}
      </v-alert>
    </v-card>
    <v-list v-if="exceptions.length">
      <v-list-item
        v-for="ex in exceptions"
        :key="ex.id"
        :title="`${memberName(ex.memberId)}: ${ex.dateFrom} – ${ex.dateTo}`"
        :subtitle="ex.home ? $t('smart-planner.attendance.home') : $t('smart-planner.attendance.away')"
      >
        <template #append>
          <v-btn variant="text" color="error" @click="removeException(ex.id)">
            {{ $t("smart-planner.rules.delete") }}
          </v-btn>
        </template>
      </v-list-item>
    </v-list>
  </v-container>
</template>

<script setup lang="ts">
import SmartPlannerAttendanceGrid from "~/components/Domain/SmartPlanner/SmartPlannerAttendanceGrid.vue";
import SmartPlannerSubNav from "~/components/Domain/SmartPlanner/SmartPlannerSubNav.vue";
import { apiErrorMessage } from "~/components/Domain/SmartPlanner/errors";
import { localDate } from "~/components/Domain/SmartPlanner/date-utils";
import { useUserApi } from "~/composables/api";
import { alert } from "~/composables/use-toast";
import type {
  PlannerAttendanceExceptionOut,
  PlannerAttendancePatternCreate,
  PlannerAttendancePatternOut,
  PlannerMemberDetail,
} from "~/lib/api/types/smart-planner";

definePageMeta({ middleware: ["auth"] });

const api = useUserApi();
const i18n = useI18n();
const auth = useMealieAuth();
useSeoMeta({ title: i18n.t("smart-planner.attendance.title") });

const canManage = computed(() => !!auth.user.value?.canManageHousehold);

const members = ref<PlannerMemberDetail[]>([]);
const pattern = ref<PlannerAttendancePatternOut[]>([]);
const exceptions = ref<PlannerAttendanceExceptionOut[]>([]);
const exceptionError = ref("");
const today = localDate(new Date());
const draft = reactive({ memberId: "", dateFrom: today, dateTo: today, home: false });

const memberItems = computed(() => members.value.map(m => ({ value: m.id, title: m.name })));
const memberName = (id: string) => members.value.find(m => m.id === id)?.name ?? "";

async function load() {
  const [m, p, e] = await Promise.all([
    api.smartPlanner.getMembers(),
    api.smartPlanner.getAttendancePattern(),
    api.smartPlanner.getAttendanceExceptions(),
  ]);
  members.value = m.data ?? [];
  pattern.value = p.data ?? [];
  exceptions.value = e.data ?? [];
}

async function savePattern(body: PlannerAttendancePatternCreate[]) {
  const { data, error } = await api.smartPlanner.putAttendancePattern(body);
  if (error) {
    alert.error(apiErrorMessage(error, i18n.t("smart-planner.error")));
    return;
  }
  pattern.value = data ?? [];
  alert.success(i18n.t("smart-planner.saved"));
}

async function addException() {
  exceptionError.value = "";
  const { error } = await api.smartPlanner.createAttendanceException({ ...draft });
  if (error) {
    exceptionError.value = apiErrorMessage(error, i18n.t("smart-planner.error"));
    return;
  }
  await load();
}

async function removeException(id: string) {
  const { error } = await api.smartPlanner.deleteAttendanceException(id);
  if (error) alert.error(apiErrorMessage(error, i18n.t("smart-planner.error")));
  await load();
}

onMounted(load);
</script>
