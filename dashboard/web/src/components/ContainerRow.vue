<script setup lang="ts">
import { computed } from "vue";
import { bytes } from "../format";
import type { Container } from "../types";
import MeterBar from "./ui/MeterBar.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ container: Container }>();

// Inside its project's group, "framed-framed-1" reads as "framed-1".
const shortName = computed(() => {
  const { name, project } = props.container;
  return project && name.startsWith(`${project}-`) ? name.slice(project.length + 1) : name;
});

// A stopped one-off job that exited cleanly is quiet; one that should run is not.
const health = computed(() => {
  const c = props.container;
  if (c.state !== "running") return { tone: c.attention ? "critical" : "muted", word: c.state || "stopped" } as const;
  if (c.health === "unhealthy") return { tone: "critical", word: "unhealthy" } as const;
  if (c.health === "starting") return { tone: "warning", word: "starting" } as const;
  return { tone: "good", word: c.health ?? "running" } as const;
});

const usage = computed(() => {
  const c = props.container;
  const parts = [c.memory_limit ? `/ ${bytes(c.memory_limit)}` : "· no cap"];
  if (c.cpu != null) parts.push(`· ${(c.cpu * 100).toFixed(c.cpu < 0.1 ? 1 : 0)}% CPU`);
  if (c.restarts) parts.push(`· ${c.restarts} restarts`);
  return parts.join(" ");
});
</script>

<template>
  <li class="row">
    <div class="name">
      <StatusMark :tone="health.tone" />
      <span class="n" :title="container.image ? `${container.name} (${container.image})` : container.name">{{ shortName }}</span>
      <span class="hint">{{ health.word }}</span>
    </div>
    <MeterBar
      v-if="container.memory_limit && container.memory != null"
      :ratio="container.memory / container.memory_limit"
      :warn="0.85"
      :label="`${container.name}: memory used of its cap`"
    />
    <span v-else />
    <span class="fig num"><b>{{ bytes(container.memory) }}</b> {{ usage }}</span>
  </li>
</template>

<style scoped>
/* Phone: the name on its own line, the meter and figures under it.
   Wider: name, meter and figures side by side. */
.row {
  display: grid; gap: 4px 12px; align-items: center;
  /* A shared minimum for the figures keeps the meters aligned row to row. */
  grid-template-columns: minmax(0, 1fr) minmax(12.5rem, auto);
  grid-template-areas: "name name" "meter fig";
}
.name { grid-area: name; display: flex; align-items: center; gap: 8px; min-width: 0; }
.row > :nth-child(2) { grid-area: meter; }
.fig { grid-area: fig; font-size: 0.8125rem; color: var(--ink-2); text-align: right; white-space: nowrap; }
.n { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 550; }
.fig b { color: var(--ink); font-weight: 600; }
@media (min-width: 720px) {
  .row { grid-template-columns: minmax(140px, 1fr) minmax(120px, 1.3fr) minmax(150px, auto); grid-template-areas: "name meter fig"; }
}
</style>
