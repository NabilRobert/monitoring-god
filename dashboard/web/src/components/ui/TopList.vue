<script setup lang="ts">
import { computed } from "vue";
import type { TopRow } from "../../model/traffic";
import MeterBar from "./MeterBar.vue";

// A ranked list: each row's bar is its share of the first row's count.
const props = defineProps<{ title: string; rows: TopRow[]; unit: string }>();
const top = computed(() => Math.max(1, ...props.rows.map((r) => r.value)));
</script>

<template>
  <div>
    <h3 class="mb-2 text-13 font-semibold text-ink-2">{{ title }}</h3>
    <ol class="flex flex-col gap-2">
      <li v-for="r in rows" :key="r.key" class="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-2.5 gap-y-0.75">
        <span class="truncate text-13" :title="r.sub ? `${r.sub}${r.label}` : r.label">
          <span v-if="r.sub" class="text-ink-2">{{ r.sub }}</span>{{ r.label }}
        </span>
        <span class="text-13 tabular-nums">{{ r.value.toLocaleString() }}</span>
        <MeterBar class="col-span-full" :ratio="r.value / top" :label="`${r.label}: ${r.value} ${unit}`" tone="" />
      </li>
    </ol>
  </div>
</template>
