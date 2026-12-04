<script setup lang="ts">
import type { FeedFilters, FeedKind } from "../types";
import RangeSwitch from "./ui/RangeSwitch.vue";

// One row, above everything it scopes: the chart and the list.
const filters = defineModel<FeedFilters>({ required: true });

const kinds: { value: FeedKind; label: string }[] = [
  { value: "", label: "All messages" },
  { value: "page", label: "Pages" },
  { value: "ticket", label: "Tickets" },
  { value: "resolved", label: "Resolved" },
];
</script>

<template>
  <form class="filters" role="search" @submit.prevent>
    <RangeSwitch v-model="filters.range" name="feed-range" />
    <select v-model="filters.kind" aria-label="Kind of message">
      <option v-for="k in kinds" :key="k.value" :value="k.value">{{ k.label }}</option>
    </select>
    <input v-model="filters.q" type="search" placeholder="Search alerts, apps, users…" aria-label="Search the feed" autocomplete="off" />
  </form>
</template>

<style scoped>
.filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
select, input[type="search"] {
  font: inherit; font-size: 0.875rem; color: var(--ink); background: var(--surface);
  border: 1px solid var(--line); border-radius: 10px; padding: 6px 10px; min-height: 34px;
}
input[type="search"] { flex: 1 1 160px; min-width: 0; }
</style>
