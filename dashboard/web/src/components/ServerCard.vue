<script setup lang="ts">
import { computed } from "vue";
import { ago, bytes, duration, percent } from "../format";
import type { State } from "../types";
import FactPill from "./ui/FactPill.vue";
import CardSection from "./ui/CardSection.vue";
import MetricRow from "./MetricRow.vue";

const props = defineProps<{ state: State }>();
const ratio = (v: number) => percent(v, 1);
const load = (v: number) => v.toFixed(2);

const m = computed(() => {
  const h = props.state.host;
  const cpus = props.state.server.cpus;
  const memUsed = h.memory_total && h.memory_available != null ? h.memory_total - h.memory_available : null;
  return {
    memRatio: memUsed != null && h.memory_total ? memUsed / h.memory_total : null,
    memDetail: memUsed != null ? `${bytes(memUsed)} of ${bytes(h.memory_total)}` : "",
    diskDetail: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * h.disk_used_ratio)} of ${bytes(h.disk_total)}` : "",
    loadPerCpu: cpus && h.load1 != null ? Math.min(1, h.load1 / cpus) : null,
    loadDetail: `${(h.load5 ?? 0).toFixed(2)} · ${(h.load15 ?? 0).toFixed(2)} (5 · 15 min)`,
    swapRatio: h.swap_total ? (h.swap_used ?? 0) / h.swap_total : null,
    swapDetail: h.swap_total ? `${bytes(h.swap_used)} of ${bytes(h.swap_total)}` : "",
  };
});
</script>

<template>
  <CardSection title="Server" title-id="server-title" :hint="state.server.uptime_s ? `up ${duration(state.server.uptime_s)}` : ''">
    <p v-if="state.errors.host" class="error-banner">Couldn't read host metrics ({{ state.errors.host }}).</p>
    <ul v-else class="grid">
      <MetricRow label="Memory" :value="percent(m.memRatio)" :detail="m.memDetail" :ratio="m.memRatio" :trend="state.host.memory_24h" :format="ratio" :max="1" />
      <MetricRow label="Disk" :value="percent(state.host.disk_used_ratio)" :detail="m.diskDetail" :ratio="state.host.disk_used_ratio" :trend="state.host.disk_24h" :format="ratio" :max="1" />
      <MetricRow label="Load" :value="state.host.load1 != null ? load(state.host.load1) : '–'" :detail="m.loadDetail" :ratio="m.loadPerCpu" :trend="state.host.load_24h" :format="load" />
      <MetricRow label="Swap" :value="m.swapRatio != null ? percent(m.swapRatio) : 'none'" :detail="m.swapDetail" :ratio="m.swapRatio" />
      <li class="facts">
        <FactPill v-if="state.server.cpus" label="CPUs" :value="String(state.server.cpus)" />
        <FactPill label="OOM kills, 24 h" :value="String(Math.round(state.host.oom_kills_24h ?? 0))" :tone="(state.host.oom_kills_24h ?? 0) > 0 ? 'bad' : ''" />
        <FactPill v-if="state.server.reboot_required" label="reboot" value="needed" tone="warn" />
        <FactPill label="metrics" :value="ago(state.host.metrics_age_s)" :tone="(state.host.metrics_age_s ?? Infinity) > 120 ? 'bad' : ''" />
      </li>
    </ul>
  </CardSection>
</template>

<style scoped>
.grid { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
.facts { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 6px; }
@media (min-width: 720px) { .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 24px; } }
</style>
