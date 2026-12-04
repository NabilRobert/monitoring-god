<script setup lang="ts">
import { computed } from "vue";
import { millis, percent } from "../format";
import type { AppProbe } from "../types";
import FactPill from "./ui/FactPill.vue";
import MeterBar from "./ui/MeterBar.vue";
import SparkLine from "./ui/SparkLine.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ app: AppProbe }>();

const where = computed(() => {
  try {
    const u = new URL(props.app.instance);
    return u.host + (u.pathname === "/" ? "" : u.pathname);
  } catch {
    return props.app.instance;
  }
});

const budget = computed(() => {
  const left = props.app.budget_left;
  if (left == null) return null;
  const tone = left < 0 ? "bad" : left < 0.25 ? "warn" : "";
  return { left, tone, text: left < 0 ? "budget spent" : `${percent(left)} budget left` } as const;
});

const cert = computed(() => {
  const d = props.app.cert_days;
  return d == null ? null : { text: `${Math.floor(d)} d`, tone: d < 3 ? "bad" : d < 14 ? "warn" : "" } as const;
});
</script>

<template>
  <li class="app">
    <div class="name">
      <div><StatusMark :tone="app.up ? 'good' : 'critical'" :label="app.up ? 'Up' : 'Down'" /> <b>{{ app.app }}</b></div>
      <span class="where" :title="app.instance">{{ where }}</span>
    </div>
    <SparkLine class="trend" :points="app.latency_24h" :label="`${app.app} response time`" :format="millis" :outages="app.outages_24h" />
    <div class="now">
      <b>{{ app.up ? millis(app.latency_s) : "down" }}</b>
      <span>response now</span>
    </div>
    <div class="facts">
      <FactPill v-if="app.uptime_24h != null" label="24 h" :value="percent(app.uptime_24h, 2)" :tone="app.uptime_24h < 0.995 ? 'warn' : ''" />
      <FactPill v-if="app.availability_28d != null" label="28 d" :value="percent(app.availability_28d, 2)" :tone="budget?.tone">
        <template v-if="budget">
          <MeterBar class="mini" :ratio="Math.max(0, budget.left)" :tone="budget.tone === 'bad' ? 'critical' : budget.tone === 'warn' ? 'warning' : ''" :label="`Error budget left: ${budget.text}`" />
          <span>{{ budget.text }}</span>
        </template>
      </FactPill>
      <FactPill v-if="cert" label="cert" :value="cert.text" :tone="cert.tone" />
      <FactPill v-if="app.commits_behind" label="behind main by" :value="`${app.commits_behind} commits`" tone="warn" />
      <FactPill v-else-if="app.commits_behind === 0" label="version" value="current" />
      <FactPill v-else-if="app.version_unknown" label="version" :value="`unknown (${app.version_unknown})`" tone="warn" />
      <FactPill v-if="app.status_code != null && app.status_code !== 200" label="HTTP" :value="app.status_code ? String(app.status_code) : 'no answer'" tone="bad" />
    </div>
  </li>
</template>

<style scoped>
.app {
  display: grid; gap: 6px 16px; padding: 12px 0; border-top: 1px solid var(--line);
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas: "name now" "trend trend" "facts facts";
}
.app:first-child { border-top: 0; padding-top: 0; }
.name { grid-area: name; min-width: 0; }
b { font-size: 1rem; }
.where { display: block; color: var(--ink-2); font-size: 0.8125rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trend { grid-area: trend; }
.now { grid-area: now; text-align: right; }
.now b { font-size: 1.125rem; font-weight: 650; }
.now span { display: block; font-size: 0.75rem; color: var(--ink-2); }
.facts { grid-area: facts; display: flex; flex-wrap: wrap; gap: 6px; }
.mini { width: 44px; height: 6px; }
@media (min-width: 720px) {
  .app { grid-template-columns: minmax(150px, 1.1fr) minmax(160px, 1.4fr) 90px; grid-template-areas: "name trend now" "facts facts facts"; align-items: center; }
}
</style>
