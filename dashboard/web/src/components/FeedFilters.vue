<script setup lang="ts">
import type { FeedFilters, FeedKind, FeedRange } from "../types";

// One row, above everything it scopes: the chart and the list.
const filters = defineModel<FeedFilters>({ required: true });

const ranges: { value: FeedRange; label: string }[] = [
  { value: "24h", label: "24 h" },
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
];
const kinds: { value: FeedKind; label: string }[] = [
  { value: "", label: "All messages" },
  { value: "page", label: "Pages" },
  { value: "ticket", label: "Tickets" },
  { value: "resolved", label: "Resolved" },
];
</script>

<template>
  <form class="filters" role="search" @submit.prevent>
    <div class="seg" role="radiogroup" aria-label="Range">
      <label v-for="r in ranges" :key="r.value">
        <input v-model="filters.range" type="radio" name="range" :value="r.value" />
        <span>{{ r.label }}</span>
      </label>
    </div>
    <select v-model="filters.kind" aria-label="Kind of message">
      <option v-for="k in kinds" :key="k.value" :value="k.value">{{ k.label }}</option>
    </select>
    <input v-model="filters.q" type="search" placeholder="Search alerts, apps, users…" aria-label="Search the feed" autocomplete="off" />
  </form>
</template>

<style scoped>
.filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.seg { display: inline-flex; background: var(--surface-2); border-radius: 10px; padding: 3px; }
.seg label { position: relative; }
.seg input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
.seg span { display: block; padding: 5px 11px; border-radius: 8px; font-size: 0.8125rem; font-weight: 550; color: var(--ink-2); }
.seg input:checked + span { background: var(--surface); color: var(--ink); box-shadow: var(--shadow); }
.seg input:focus-visible + span { outline: 3px solid var(--focus); }
select, input[type="search"] {
  font: inherit; font-size: 0.875rem; color: var(--ink); background: var(--surface);
  border: 1px solid var(--line); border-radius: 10px; padding: 6px 10px; min-height: 34px;
}
input[type="search"] { flex: 1 1 160px; min-width: 0; }
</style>
