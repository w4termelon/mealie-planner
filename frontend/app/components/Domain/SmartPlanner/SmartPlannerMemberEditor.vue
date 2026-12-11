<template>
  <v-card class="mb-4" :data-test="`member-${member?.id ?? 'new'}`">
    <v-card-text class="d-flex flex-column ga-3">
      <div class="d-flex flex-wrap ga-3 align-center">
        <v-text-field
          v-if="linked"
          :model-value="name"
          :label="$t('smart-planner.settings.member-name')"
          :hint="$t('smart-planner.settings.linked-account')"
          persistent-hint
          prepend-inner-icon="mdi-account"
          readonly
          style="max-width: 280px"
          data-test="member-name-linked"
        />
        <v-combobox
          v-else
          v-model="choice"
          :items="userItems"
          :label="$t('smart-planner.settings.member-name')"
          :hint="$t('smart-planner.settings.member-name-hint')"
          persistent-hint
          style="max-width: 280px"
          data-test="member-name"
        />
        <v-text-field
          v-model.number="portionFactor"
          type="number"
          min="0"
          step="0.1"
          :label="$t('smart-planner.settings.portion-factor')"
          :error="portionFactor < 0"
          hide-details
          style="max-width: 160px"
        />
        <v-switch v-model="active" color="primary" :label="$t('smart-planner.rules.active')" hide-details />
      </div>
      <v-expansion-panels v-if="groups.length" variant="accordion">
        <v-expansion-panel :title="$t('smart-planner.settings.taste-preferences')">
          <v-expansion-panel-text>
            <div v-for="group in groups" :key="group.dimension" class="mb-3">
              <div class="text-subtitle-2">
                {{ $t(`smart-planner.filters.${group.dimension}`) }}
              </div>
              <div v-for="tag in group.tags" :key="tag.id" class="d-flex align-center ga-3">
                <span style="min-width: 140px">{{ tag.name }}</span>
                <v-btn-toggle v-model="levels[tag.id]" density="compact" variant="outlined" mandatory :data-test="`pref-${tag.id}`">
                  <v-btn v-for="level in LEVELS" :key="level" :value="level" size="small">
                    {{ $t(`smart-planner.settings.level-${level}`) }}
                  </v-btn>
                </v-btn-toggle>
              </div>
            </div>
          </v-expansion-panel-text>
        </v-expansion-panel>
      </v-expansion-panels>
      <v-alert v-if="error" type="error" variant="tonal">
        {{ error }}
      </v-alert>
    </v-card-text>
    <v-card-actions>
      <v-btn color="primary" :disabled="!name || portionFactor < 0" @click="save">
        {{ $t("smart-planner.save") }}
      </v-btn>
      <v-btn v-if="member && !linked" color="error" variant="text" @click="emit('delete')">
        {{ $t("smart-planner.rules.delete") }}
      </v-btn>
    </v-card-actions>
  </v-card>
</template>

<script setup lang="ts">
import type {
  PlannerMemberCreate,
  PlannerMemberDetail,
  PlannerPreferenceItem,
} from "~/lib/api/types/smart-planner";

type Level = PlannerPreferenceItem["level"] | "none";
const LEVELS: Level[] = ["love", "like", "none", "dislike", "never"];

type Account = { id: string; name: string };

const props = defineProps<{
  member: PlannerMemberDetail | null;
  /** The household's accounts that no other member is linked to. */
  users: Account[];
  groups: { dimension: string; tags: { id: string; name: string }[] }[];
  error?: string;
}>();
const emit = defineEmits<{
  save: [member: PlannerMemberCreate, preferences: PlannerPreferenceItem[]];
  delete: [];
}>();

// A member linked to an account of the household keeps it: the planner would add the account again at once.
const linked = computed(() => !!props.member?.userId && props.users.some(u => u.id === props.member?.userId));

// One field for both: picking an account links it and takes its name, typed text is a guest without an account.
const choice = ref<string | { value: string; title: string } | null>(props.member?.name ?? "");
const name = computed(() => (typeof choice.value === "string" ? choice.value.trim() : choice.value?.title ?? ""));
const userId = computed(() => {
  if (linked.value) return props.member?.userId ?? null;
  return choice.value && typeof choice.value === "object" ? choice.value.value : null;
});
const portionFactor = ref(props.member?.portionFactor ?? 1);
const active = ref(props.member?.active ?? true);
const levels = ref<Record<string, Level>>({});
watchEffect(() => {
  const next: Record<string, Level> = {};
  for (const g of props.groups) for (const t of g.tags) next[t.id] = "none";
  for (const p of props.member?.preferences ?? []) next[p.tagId] = p.level;
  levels.value = next;
});

const userItems = computed(() => props.users.map(u => ({ value: u.id, title: u.name })));

function save() {
  const preferences = Object.entries(levels.value)
    .filter((entry): entry is [string, PlannerPreferenceItem["level"]] => entry[1] !== "none")
    .map(([tagId, level]) => ({ tagId, level }));
  emit("save", { name: name.value, userId: userId.value, portionFactor: portionFactor.value, active: active.value }, preferences);
}
</script>
