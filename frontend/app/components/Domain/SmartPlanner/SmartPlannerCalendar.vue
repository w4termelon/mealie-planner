<template>
  <div class="planner-grid">
    <div v-for="n in offset" :key="`pad-${n}`" class="planner-pad" />
    <v-card
      v-for="d in days"
      :key="d.date"
      data-test="planner-day"
      class="planner-cell pa-2"
      :class="{ 'planner-cell-muted': d.kind === 'nobody_home' }"
      variant="outlined"
      @click="emit('select', d)"
    >
      <div :data-test="`planner-day-${d.date}`" class="planner-cell-body">
        <div class="d-flex align-center">
          <span class="text-caption font-weight-bold">{{ dayLabel(d.date) }}</span>
          <v-spacer />
          <v-icon v-if="d.locked" data-test="lock-icon" size="small" :aria-label="$t('smart-planner.locked')">
            {{ icons.lock }}
          </v-icon>
        </div>
        <div class="text-overline">
          {{ $t(`smart-planner.kind.${KIND_KEYS[d.kind]}`) }}
        </div>
        <div v-if="d.recipe" class="text-body-2 font-weight-medium">
          {{ d.recipe.name }}
        </div>
        <div v-if="d.portions" class="text-caption">
          {{ $t("smart-planner.portions", { count: d.portions }) }}
        </div>
        <v-chip v-if="d.flags.includes('missing_servings')" data-test="missing-servings" size="x-small" color="warning" class="mt-1">
          {{ $t("smart-planner.missing-servings") }}
        </v-chip>
      </div>
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { parseDate as parse } from "./date-utils";
import { icons } from "~/lib/icons";
import type { PlanDayOut } from "~/lib/api/types/smart-planner";

const props = defineProps<{ days: PlanDayOut[] }>();
const emit = defineEmits<{ select: [day: PlanDayOut] }>();

const { locale } = useI18n();

const KIND_KEYS: Record<PlanDayOut["kind"], string> = {
  cook: "cook",
  leftovers: "leftovers",
  convenience: "convenience",
  eat_out: "eatOut",
  takeout: "takeout",
  nobody_home: "nobodyHome",
  no_match: "noMatch",
};

function dayLabel(date: string) {
  return parse(date).toLocaleDateString(locale.value, { weekday: "short", day: "numeric", month: "short" });
}

// Monday-first leading blanks so the first day lands in its weekday column (hidden on phones)
const offset = computed(() => (props.days.length ? (parse(props.days[0]!.date).getDay() + 6) % 7 : 0));
</script>

<style scoped>
.planner-grid {
  display: grid;
  gap: 8px;
  grid-template-columns: 1fr;
}
.planner-pad {
  display: none;
}
.planner-cell {
  cursor: pointer;
}
.planner-cell-muted {
  opacity: 0.6;
}
@media (min-width: 960px) {
  .planner-grid {
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
  .planner-pad {
    display: block;
  }
}
</style>
