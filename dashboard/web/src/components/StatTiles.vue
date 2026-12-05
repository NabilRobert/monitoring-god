<script setup lang="ts">
import { AppWindow, Container, HardDrive, MemoryStick } from "@lucide/vue";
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
    {
      label: "Apps up",
      icon: AppWindow,
      value: `${s.apps.length - down.length}`,
      unit: `/ ${s.apps.length}`,
      sub: down.length ? `down: ${down.join(", ")}` : "every probe passing",
    },
    {
      label: "Containers",
      icon: Container,
      value: `${s.containers.filter((c) => c.state === "running").length}`,
      unit: `/ ${s.containers.length}`,
      sub: unhealthy ? `${unhealthy} unhealthy` : "running",
    },
    {
      label: "Memory used",
      icon: MemoryStick,
      value: percent(used != null && h.memory_total ? used / h.memory_total : null),
      sub: used != null ? `${bytes(used)} of ${bytes(h.memory_total)}` : "",
      trend: h.memory_24h,
    },
    {
      label: "Disk used",
      icon: HardDrive,
      value: percent(h.disk_used_ratio),
      sub: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * (1 - h.disk_used_ratio))} free` : "",
      trend: h.disk_24h,
    },
  ];
});
</script>

<template>
  <ul class="tiles">
    <li v-for="t in tiles" :key="t.label" class="tile">
      <div class="head">
        <span class="label">{{ t.label }}</span>
        <span class="chip" aria-hidden="true"><component :is="t.icon" :size="16" :stroke-width="1.75" /></span>
      </div>
      <span class="value">{{ t.value }}<small v-if="t.unit"> {{ t.unit }}</small></span>
      <span class="sub">{{ t.sub }}</span>
      <SparkLine v-if="t.trend" class="trend" :points="t.trend" :label="t.label" :format="ratio" :max="1" :height="30" />
    </li>
  </ul>
</template>

<style scoped>
.tiles { display: grid; gap: 12px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.tile {
  background: var(--surface); border: 1px solid var(--edge); border-radius: var(--radius); box-shadow: var(--shadow);
  padding: 14px 16px; display: flex; flex-direction: column; gap: 2px; min-width: 0;
}
.head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
.label { font-size: 0.8125rem; font-weight: 600; color: var(--ink-2); }
.chip { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 10px; background: var(--surface-2); color: var(--accent-strong); flex: none; }
.value { font-size: 1.875rem; font-weight: 700; line-height: 1.1; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
small { font-size: 0.9375rem; color: var(--ink-3); font-weight: 550; letter-spacing: 0; }
.sub { font-size: 0.75rem; color: var(--ink-2); min-height: 1.1em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trend { margin-top: 8px; }
@media (min-width: 720px) { .tiles { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; } .tile { padding: 16px 18px; } }
</style>
