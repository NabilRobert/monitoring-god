<script setup lang="ts">
import { Server } from "@lucide/vue";
import { computed } from "vue";
import { ago, bytes, duration, level, percent, type Level } from "../format";
import type { Point, State } from "../types";
import FactPill from "./ui/FactPill.vue";
import CardSection from "./ui/CardSection.vue";
import RingGauge from "./ui/RingGauge.vue";
import SparkLine from "./ui/SparkLine.vue";

const props = defineProps<{ state: State }>();
const ratio = (v: number) => percent(v, 1);
const load = (v: number) => v.toFixed(2);

interface Ring {
  label: string;
  ratio: number | null;
  value: string;
  detail: string;
  level: Level;
  trend?: Point[];
  format: (v: number) => string;
  max?: number;
}

const WORD: Record<Level, string> = { "": "", warning: "high", critical: "very high" };

const rings = computed<Ring[]>(() => {
  const h = props.state.host;
  const cpus = props.state.server.cpus;
  const memUsed = h.memory_total && h.memory_available != null ? h.memory_total - h.memory_available : null;
  const memRatio = memUsed != null && h.memory_total ? memUsed / h.memory_total : null;
  const loadPerCpu = cpus && h.load1 != null ? h.load1 / cpus : null;
  const swapRatio = h.swap_total ? (h.swap_used ?? 0) / h.swap_total : null;
  return [
    {
      label: "Memory",
      ratio: memRatio,
      value: percent(memRatio),
      detail: memUsed != null ? `${bytes(memUsed)} of ${bytes(h.memory_total)}` : "",
      level: level(memRatio),
      trend: h.memory_24h,
      format: ratio,
      max: 1,
    },
    {
      label: "Disk",
      ratio: h.disk_used_ratio ?? null,
      value: percent(h.disk_used_ratio),
      detail: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * h.disk_used_ratio)} of ${bytes(h.disk_total)}` : "",
      level: level(h.disk_used_ratio),
      trend: h.disk_24h,
      format: ratio,
      max: 1,
    },
    {
      label: "Load",
      ratio: loadPerCpu == null ? null : Math.min(1, loadPerCpu),
      value: h.load1 != null ? load(h.load1) : "–",
      detail: `${cpus ? `${cpus} CPUs · ` : ""}5 min ${(h.load5 ?? 0).toFixed(2)}`,
      level: level(loadPerCpu, 1, 2),
      trend: h.load_24h,
      format: load,
    },
    {
      label: "Swap",
      ratio: swapRatio,
      value: swapRatio != null ? percent(swapRatio) : "none",
      detail: h.swap_total ? `${bytes(h.swap_used)} of ${bytes(h.swap_total)}` : "no swap set up",
      level: level(swapRatio),
      format: ratio,
    },
  ];
});
</script>

<template>
  <CardSection title="Server" title-id="server-title" :icon="Server" :hint="state.server.uptime_s ? `up ${duration(state.server.uptime_s)}` : ''">
    <p v-if="state.errors.host" class="error-banner">Couldn't read host metrics ({{ state.errors.host }}).</p>
    <template v-else>
      <ul class="rings">
        <li v-for="r in rings" :key="r.label" class="ring-cell">
          <RingGauge :ratio="r.ratio" :value="r.value" :caption="WORD[r.level] || r.label.toLowerCase()" :label="r.label" :level="r.level" />
          <div class="meta">
            <b>{{ r.label }}</b>
            <span>{{ r.detail }}</span>
          </div>
          <SparkLine v-if="r.trend" class="trend" :points="r.trend" :label="`${r.label}, 24 h`" :format="r.format" :max="r.max" :height="28" />
        </li>
      </ul>
      <div class="facts">
        <FactPill label="OOM kills, 24 h" :value="String(Math.round(state.host.oom_kills_24h ?? 0))" :tone="(state.host.oom_kills_24h ?? 0) > 0 ? 'bad' : ''" />
        <FactPill v-if="state.server.reboot_required" label="reboot" value="needed" tone="warn" />
        <FactPill label="metrics" :value="ago(state.host.metrics_age_s)" :tone="(state.host.metrics_age_s ?? Infinity) > 120 ? 'bad' : ''" />
      </div>
    </template>
  </CardSection>
</template>

<style scoped>
.rings { display: grid; gap: 12px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.ring-cell {
  display: flex; flex-direction: column; align-items: center; gap: 10px; min-width: 0;
  padding: 16px 12px 12px; border-radius: var(--radius-sm); background: var(--surface-2);
}
.meta { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 1px; }
.meta b { font-size: 0.875rem; }
.meta span { font-size: 0.75rem; color: var(--ink-2); }
.trend { width: 100%; }
.facts { display: flex; flex-wrap: wrap; gap: 6px; }
@media (min-width: 720px) { .rings { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; } }
</style>
