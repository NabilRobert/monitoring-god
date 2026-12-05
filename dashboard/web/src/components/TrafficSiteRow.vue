<script setup lang="ts">
import { computed } from "vue";
import { bytes, millis, percent } from "../format";
import type { TrafficSite } from "../types";
import BarChart from "./ui/BarChart.vue";
import FactPill from "./ui/FactPill.vue";

const props = defineProps<{ site: TrafficSite; stepS: number }>();

// Server errors: 1% is worth a look, 5% is a problem. The word is in the
// pill too, so the color never says it alone.
const errorTone = computed(() => {
  const r = props.site.error_ratio ?? 0;
  return r >= 0.05 ? "bad" : r >= 0.01 ? "warn" : "";
});
</script>

<template>
  <li class="site">
    <div class="head">
      <span class="name">{{ site.site }}</span>
      <span class="views"><b>{{ site.views.toLocaleString() }}</b> page {{ site.views === 1 ? "view" : "views" }}</span>
    </div>
    <BarChart :bars="site.bars" :step-s="stepS" unit="page view" :height="64" />
    <div class="facts">
      <FactPill label="Visitors / day" :value="site.visitors_per_day.toLocaleString()" />
      <FactPill label="Server errors" :value="percent(site.error_ratio, 1)" :tone="errorTone" />
      <FactPill v-if="site.p95_s != null" label="Slowest 5%" :value="`over ${millis(site.p95_s)}`" />
      <FactPill label="Sent" :value="bytes(site.bytes)" />
      <FactPill label="Bots" :value="percent(site.bot_ratio)" />
      <FactPill v-if="site.scanner_hits" label="Scanner hits" :value="site.scanner_hits.toLocaleString()" />
    </div>
  </li>
</template>

<style scoped>
.site {
  display: flex; flex-direction: column; gap: 10px; min-width: 0;
  padding: 14px 16px; border-radius: var(--radius-sm); background: var(--surface-2);
}
.head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.name { font-weight: 650; overflow-wrap: anywhere; }
.views { font-size: 0.8125rem; color: var(--ink-2); }
.views b { font-size: 1.25rem; color: var(--ink); font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }
.facts { display: flex; flex-wrap: wrap; gap: 6px; --pill-bg: var(--surface-3); }
</style>
