<script setup lang="ts">
import { computed } from "vue";
import { bytes, percent } from "../format";
import type { State } from "../types";
import SparkLine from "./ui/SparkLine.vue";

const props = defineProps<{ state: State }>();
const ratio = (v: number) => percent(v, 1);

const tiles = computed(() => {
  const s = props.state;
  const h = s.host;
  const used = h.memory_total && h.memory_available != null ? h.memory_total - h.memory_available : null;
  const down = s.apps.filter((a) => !a.up).map((a) => a.app);
  const unhealthy = s.containers.filter((c) => c.health === "unhealthy").length;
  return [
    { label: "Apps up", value: `${s.apps.length - down.length}`, unit: `/ ${s.apps.length}`, sub: down.join(", ") || "every probe passing" },
    {
      label: "Containers",
      value: `${s.containers.filter((c) => c.state === "running").length}`,
      unit: `/ ${s.containers.length}`,
      sub: unhealthy ? `${unhealthy} unhealthy` : "running",
    },
    {
      label: "Memory used",
      value: percent(used != null && h.memory_total ? used / h.memory_total : null),
      sub: used != null ? `${bytes(used)} of ${bytes(h.memory_total)}` : "",
      trend: h.memory_24h,
    },
    {
      label: "Disk used",
      value: percent(h.disk_used_ratio),
      sub: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * (1 - h.disk_used_ratio))} free` : "",
      trend: h.disk_24h,
    },
  ];
});
</script>

<template>
  <div class="tiles">
    <div v-for="t in tiles" :key="t.label" class="tile">
      <span class="label">{{ t.label }}</span>
      <span class="value">{{ t.value }}<small v-if="t.unit"> {{ t.unit }}</small></span>
      <span class="sub">{{ t.sub }}</span>
      <SparkLine v-if="t.trend" :points="t.trend" :label="t.label" :format="ratio" :max="1" :height="28" />
    </div>
  </div>
</template>

<style scoped>
.tiles { display: grid; gap: 10px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.tile { background: var(--surface); border-radius: var(--radius); box-shadow: var(--shadow); padding: 12px 14px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.label { color: var(--ink-2); font-size: 0.8125rem; }
.value { font-size: 1.5rem; font-weight: 650; line-height: 1.2; }
small { font-size: 0.875rem; color: var(--ink-2); font-weight: 500; }
.sub { font-size: 0.75rem; color: var(--ink-2); min-height: 1em; margin-bottom: 4px; }
@media (min-width: 720px) { .tiles { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; } }
</style>
