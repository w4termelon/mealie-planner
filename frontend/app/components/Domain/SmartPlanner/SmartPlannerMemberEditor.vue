<template>
  <v-card class="mb-4" :data-test="`member-${member?.id ?? 'new'}`">
    <v-card-text class="d-flex flex-column ga-3">
      <div class="d-flex flex-wrap ga-3 align-center">
        <v-text-field v-model="name" :label="$t('smart-planner.settings.member-name')" hide-details style="max-width: 240px" />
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
        <v-select
          v-model="userId"
          :items="userItems"
          clearable
          :label="$t('smart-planner.settings.linked-user')"
          hide-details
          style="max-width: 240px"
        />
        <v-switch v-model="active" :label="$t('smart-planner.rules.active')" hide-details />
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
      <v-btn v-if="member" color="error" variant="text" @click="emit('delete')">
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

const props = defineProps<{
  member: PlannerMemberDetail | null;
  users: { id: string; name: string }[];
  groups: { dimension: string; tags: { id: string; name: string }[] }[];
  error?: string;
}>();
const emit = defineEmits<{
  save: [member: PlannerMemberCreate, preferences: PlannerPreferenceItem[]];
  delete: [];
}>();

const name = ref(props.member?.name ?? "");
const portionFactor = ref(props.member?.portionFactor ?? 1);
const userId = ref<string | null>(props.member?.userId ?? null);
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
