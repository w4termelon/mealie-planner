<template>
  <div class="planner-grid">
    <div v-for="n in offset" :key="`pad-${n}`" class="planner-pad" />
    <template v-for="cell in cells" :key="cell.date">
      <v-card v-if="!cell.day" data-test="planner-day-empty" class="planner-cell-empty pa-2" variant="outlined">
        <span class="text-caption">{{ dayLabel(cell.date, locale) }}</span>
        <div class="text-caption">
          {{ $t("smart-planner.not-planned") }}
        </div>
      </v-card>
      <v-card
        v-else
        data-test="planner-day"
        class="planner-cell pa-2"
        :class="{ 'planner-cell-muted': cell.day.kind === 'nobody_home' }"
        variant="outlined"
        @click="emit('select', cell.day)"
      >
        <div :data-test="`planner-day-${cell.date}`" class="planner-cell-body">
          <div class="d-flex align-center">
            <span class="text-caption font-weight-bold">{{ dayLabel(cell.date, locale) }}</span>
            <v-spacer />
            <v-icon v-if="cell.day.locked" data-test="lock-icon" size="small" :aria-label="$t('smart-planner.locked')">
              {{ icons.lock }}
            </v-icon>
          </div>
          <div class="text-overline">
            {{ $t(`smart-planner.kind.${KIND_KEYS[cell.day.kind]}`) }}
          </div>
          <RecipeCardImage
            v-if="cell.day.recipe?.image"
            data-test="recipe-thumb"
            class="rounded mb-1"
            :recipe-id="cell.day.recipe.id"
            :image-version="cell.day.recipe.image"
            small
            :height="72"
            :min-height="72"
          />
          <div v-if="cell.day.recipe" class="text-body-2 font-weight-medium">
            {{ cell.day.recipe.name }}
          </div>
          <div v-if="cell.day.kind === 'convenience'" class="text-body-2" data-test="convenience-item">
            {{ cell.day.convenienceItemName ?? $t("smart-planner.buy-convenience") }}
          </div>
          <div v-if="cell.day.label" class="text-body-2" data-test="day-label">
            {{ cell.day.label }}
          </div>
          <div v-if="cell.day.portions" class="text-caption">
            {{ $t("smart-planner.portions", { count: cell.day.portions }) }}
          </div>
          <div
            v-if="cell.day.membersHome.length"
            class="text-caption"
            data-test="members-home"
            :title="cell.day.membersHome.join(', ')"
            :aria-label="$t('smart-planner.members-home', { names: cell.day.membersHome.join(', ') })"
          >
            {{ initials(cell.day.membersHome) }}
          </div>
          <v-chip v-if="cell.day.flags.includes('missing_servings')" data-test="missing-servings" size="x-small" color="warning" class="mt-1">
            {{ $t("smart-planner.missing-servings") }}
          </v-chip>
        </div>
      </v-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { dayLabel, eachDate, parseDate } from "./date-utils";
import RecipeCardImage from "~/components/Domain/Recipe/RecipeCardImage.vue";
import { icons } from "~/lib/icons";
import type { PlanDayOut } from "~/lib/api/types/smart-planner";

// from/to are the visible range; they default to the span of `days`
const props = defineProps<{ days: PlanDayOut[]; from?: string; to?: string }>();
const emit = defineEmits<{ select: [day: PlanDayOut] }>();

const { locale } = useI18n();

const KIND_KEYS: Record<PlanDayOut["kind"], string> = {
  cook: "cook",
  leftovers: "leftovers",
  convenience: "convenience",
  eat_out: "eatOut",
  takeout: "takeout",
  delivery: "delivery",
  nobody_home: "nobodyHome",
  no_match: "noMatch",
};

const initials = (names: string[]) => names.map(n => n.trim().charAt(0).toUpperCase()).join(" ");

const start = computed(() => props.from ?? props.days.map(d => d.date).sort()[0] ?? "");
const end = computed(() => props.to ?? props.days.map(d => d.date).sort().at(-1) ?? "");

// one cell per date in the range; dates without a plan day get a placeholder
const cells = computed(() => {
  const byDate = new Map(props.days.map(d => [d.date, d]));
  return start.value ? eachDate(start.value, end.value).map(date => ({ date, day: byDate.get(date) })) : [];
});

// Monday-first leading blanks so the first date lands in its weekday column (hidden on phones)
const offset = computed(() => (start.value ? (parseDate(start.value).getDay() + 6) % 7 : 0));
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
.planner-cell-empty {
  opacity: 0.5;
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
