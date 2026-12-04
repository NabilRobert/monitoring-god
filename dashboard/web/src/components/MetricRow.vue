<script setup lang="ts">
import type { Point } from "../types";
import MeterBar from "./ui/MeterBar.vue";
import SparkLine from "./ui/SparkLine.vue";

defineProps<{
  label: string;
  value: string;
  detail?: string;
  ratio?: number | null;
  trend?: Point[];
  format?: (v: number) => string;
  max?: number;
}>();
</script>

<template>
  <li class="metric">
    <div class="head">
      <span>{{ label }}</span>
      <b>{{ value }} <small v-if="detail">{{ detail }}</small></b>
    </div>
    <MeterBar v-if="ratio != null" :ratio="ratio" :label="label" />
    <SparkLine v-if="trend && format" :points="trend" :label="label" :format="format" :max="max" />
  </li>
</template>

<style scoped>
.metric { display: grid; gap: 6px; }
.head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.head span { color: var(--ink-2); font-size: 0.8125rem; }
b { font-weight: 650; text-align: right; }
small { color: var(--ink-2); font-weight: 500; }
</style>
