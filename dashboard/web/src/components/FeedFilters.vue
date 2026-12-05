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

const field = "min-h-8.5 rounded-[10px] border border-line bg-surface px-2.5 py-1.5 text-14 text-ink";
</script>

<template>
  <form class="flex flex-wrap items-center gap-2" role="search" @submit.prevent>
    <RangeSwitch v-model="filters.range" name="feed-range" />
    <select v-model="filters.kind" :class="field" aria-label="Kind of message">
      <option v-for="k in kinds" :key="k.value" :value="k.value">{{ k.label }}</option>
    </select>
    <input
      v-model="filters.q"
      :class="[field, 'min-w-0 flex-[1_1_160px]']"
      type="search"
      placeholder="Search alerts, apps, users…"
      aria-label="Search the feed"
      autocomplete="off"
    />
  </form>
</template>
