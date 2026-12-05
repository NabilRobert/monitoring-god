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
  <div class="inline-flex rounded-[10px] bg-surface-2 p-0.75" role="radiogroup" aria-label="Range">
    <label v-for="r in ranges" :key="r.value" class="relative">
      <input v-model="range" class="peer absolute inset-0 m-0 cursor-pointer opacity-0" type="radio" :name="name" :value="r.value" />
      <span
        class="block rounded-lg px-2.75 py-1.25 text-13 font-[550] text-ink-2 peer-checked:bg-surface peer-checked:text-ink peer-checked:shadow-card peer-focus-visible:outline-3 peer-focus-visible:outline-focus"
      >{{ r.label }}</span>
    </label>
  </div>
</template>
