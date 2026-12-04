<script setup lang="ts">
import type { FeedRange } from "../../types";

// The same three ranges everywhere: the feed and the traffic.
const range = defineModel<FeedRange>({ required: true });
defineProps<{ name: string }>();

const ranges: { value: FeedRange; label: string }[] = [
  { value: "24h", label: "24 h" },
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
];
</script>

<template>
  <div class="seg" role="radiogroup" aria-label="Range">
    <label v-for="r in ranges" :key="r.value">
      <input v-model="range" type="radio" :name="name" :value="r.value" />
      <span>{{ r.label }}</span>
    </label>
  </div>
</template>

<style scoped>
.seg { display: inline-flex; background: var(--surface-2); border-radius: 10px; padding: 3px; }
label { position: relative; }
input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
span { display: block; padding: 5px 11px; border-radius: 8px; font-size: 0.8125rem; font-weight: 550; color: var(--ink-2); }
input:checked + span { background: var(--surface); color: var(--ink); box-shadow: var(--shadow); }
input:focus-visible + span { outline: 3px solid var(--focus); }
</style>
