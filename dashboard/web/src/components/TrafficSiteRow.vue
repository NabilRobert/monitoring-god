<script setup lang="ts">
import { bytes, millis, percent } from "../format";
import { errorTone } from "../model/traffic";
import type { TrafficSite } from "../types";
import BarChart from "./ui/BarChart.vue";
import FactPill from "./ui/FactPill.vue";

defineProps<{ site: TrafficSite; stepS: number }>();
</script>

<template>
  <li class="flex min-w-0 flex-col gap-2.5 rounded-inner bg-surface-2 px-4 py-3.5">
    <div class="flex flex-wrap items-baseline justify-between gap-2">
      <span class="font-[650] wrap-anywhere">{{ site.site }}</span>
      <span class="text-13 text-ink-2">
        <b class="text-20 tracking-[-0.01em] text-ink tabular-nums">{{ site.views.toLocaleString() }}</b> page {{ site.views === 1 ? "view" : "views" }}
      </span>
    </div>
    <BarChart :bars="site.bars" :step-s="stepS" unit="page view" :height="64" />
    <!-- The pills sit on a tinted panel: one step lighter keeps them visible. -->
    <div class="flex flex-wrap gap-1.5 [--pill-bg:var(--color-surface-3)]">
      <FactPill label="Visitors / day" :value="site.visitors_per_day.toLocaleString()" />
      <!-- The word is in the pill too, so the color never says it alone. -->
      <FactPill label="Server errors" :value="percent(site.error_ratio, 1)" :tone="errorTone(site)" />
      <FactPill v-if="site.p95_s != null" label="Slowest 5%" :value="`over ${millis(site.p95_s)}`" />
      <FactPill label="Sent" :value="bytes(site.bytes)" />
      <FactPill label="Bots" :value="percent(site.bot_ratio)" />
      <FactPill v-if="site.scanner_hits" label="Scanner hits" :value="site.scanner_hits.toLocaleString()" />
    </div>
  </li>
</template>
