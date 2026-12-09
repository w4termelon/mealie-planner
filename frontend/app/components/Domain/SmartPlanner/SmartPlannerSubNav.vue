<template>
  <v-tabs :model-value="active" class="mb-4" density="compact" data-test="smart-planner-nav">
    <v-tab v-for="item in items" :key="item.to" :value="item.to" :to="item.to" exact>
      {{ $t(item.label) }}
    </v-tab>
  </v-tabs>
</template>

<script setup lang="ts">
const base = "/household/smart-planner";
const items = [
  { to: base, label: "smart-planner.nav.plan" },
  { to: `${base}/find`, label: "smart-planner.nav.find" },
  { to: `${base}/attendance`, label: "smart-planner.nav.attendance" },
  { to: `${base}/rules`, label: "smart-planner.nav.rules" },
  { to: `${base}/convenience`, label: "smart-planner.nav.convenience" },
  { to: `${base}/settings`, label: "smart-planner.nav.settings" },
];

// the tab of the current page (a trailing slash would otherwise match no tab)
const route = useRoute();
const active = computed(() => route.path.replace(/\/+$/, ""));
</script>
