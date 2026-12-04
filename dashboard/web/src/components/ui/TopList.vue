<script setup lang="ts">
import { computed } from "vue";
import MeterBar from "./MeterBar.vue";

// A ranked list: each row's bar is its share of the first row's count.
const props = defineProps<{ title: string; rows: { key: string; label: string; sub?: string; value: number }[]; unit: string }>();
const top = computed(() => Math.max(1, ...props.rows.map((r) => r.value)));
</script>

<template>
  <div class="top-list">
    <h3>{{ title }}</h3>
    <ol>
      <li v-for="r in rows" :key="r.key">
        <span class="label" :title="r.sub ? `${r.sub}${r.label}` : r.label">
          <span v-if="r.sub" class="sub">{{ r.sub }}</span>{{ r.label }}
        </span>
        <span class="value">{{ r.value.toLocaleString() }}</span>
        <MeterBar class="bar" :ratio="r.value / top" :label="`${r.label}: ${r.value} ${unit}`" tone="" />
      </li>
    </ol>
  </div>
</template>

<style scoped>
h3 { font-size: 0.8125rem; color: var(--ink-2); font-weight: 600; margin: 0 0 8px; }
ol { display: flex; flex-direction: column; gap: 8px; }
li { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 3px 10px; align-items: baseline; }
.label { font-size: 0.8125rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sub { color: var(--ink-2); }
.value { font-size: 0.8125rem; font-variant-numeric: tabular-nums; }
.bar { grid-column: 1 / -1; }
</style>
