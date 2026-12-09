<template>
  <div>
    <v-table density="compact">
      <thead>
        <tr>
          <th />
          <th v-for="(label, day) in weekdayLabels" :key="day" class="text-center">
            {{ label }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="member in members" :key="member.id">
          <td>{{ member.name }}</td>
          <td v-for="day in 7" :key="day" class="text-center">
            <input
              v-model="home[`${member.id}:${day - 1}`]"
              type="checkbox"
              class="attendance-toggle"
              :data-test="`attendance-${member.id}-${day - 1}`"
              :aria-label="`${member.name} ${weekdayLabels[day - 1]}`"
            >
          </td>
        </tr>
      </tbody>
    </v-table>
    <v-btn class="mt-4" color="primary" data-test="attendance-save" @click="save">
      {{ $t("smart-planner.save") }}
    </v-btn>
  </div>
</template>

<script setup lang="ts">
import type { PlannerAttendancePatternCreate } from "~/lib/api/types/smart-planner";

const props = defineProps<{
  members: { id: string; name: string }[];
  pattern: { memberId: string; weekday: number; home: boolean }[];
}>();
const emit = defineEmits<{ save: [pattern: PlannerAttendancePatternCreate[]] }>();

const { locale } = useI18n();
// 2024-01-01 is a Monday; weekday 0 = Monday, matching the API
const weekdayLabels = computed(() =>
  Array.from({ length: 7 }, (_, d) => new Date(2024, 0, 1 + d).toLocaleDateString(locale.value, { weekday: "short" })),
);

const home = ref<Record<string, boolean>>({});
watchEffect(() => {
  const next: Record<string, boolean> = {};
  for (const m of props.members) {
    for (let d = 0; d < 7; d++) next[`${m.id}:${d}`] = true;
  }
  for (const p of props.pattern) next[`${p.memberId}:${p.weekday}`] = p.home;
  home.value = next;
});

function save() {
  emit("save", props.members.flatMap(m =>
    Array.from({ length: 7 }, (_, weekday) => ({ memberId: m.id, weekday, home: home.value[`${m.id}:${weekday}`] ?? true })),
  ));
}
</script>
