<script setup lang="ts">
import { Globe } from "@lucide/vue";
import { computed } from "vue";
import { millis, percent } from "../format";
import { appHost, certFact, errorBudget, uptimeTone } from "../model/apps";
import { errorTone } from "../model/traffic";
import type { AppProbe, TrafficSite } from "../types";
import FactPill from "./ui/FactPill.vue";
import MeterBar from "./ui/MeterBar.vue";
import SparkLine from "./ui/SparkLine.vue";
import StatusMark from "./ui/StatusMark.vue";

// `site`: its website's last 24 h, when the front Caddy serves it (model/apps.ts).
const props = defineProps<{ app: AppProbe; site?: TrafficSite }>();

const where = computed(() => appHost(props.app.instance));
const budget = computed(() => errorBudget(props.app));
const cert = computed(() => certFact(props.app));
</script>

<!-- Phone: name and response time, the trend under them, then the facts.
     Wider: name, trend and response time in one row. -->
<template>
  <li
    class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1.5 border-t border-line py-3 [grid-template-areas:'name_now'_'trend_trend'_'facts_facts'] first:border-t-0 first:pt-0 sm:grid-cols-[minmax(150px,1.1fr)_minmax(160px,1.4fr)_90px] sm:items-center sm:[grid-template-areas:'name_trend_now'_'facts_facts_facts']"
  >
    <div class="min-w-0 [grid-area:name]">
      <div><StatusMark :tone="app.up ? 'good' : 'critical'" :label="app.up ? 'Up' : 'Down'" /> <b class="text-16">{{ app.app }}</b></div>
      <span class="block truncate text-13 text-ink-2" :title="app.instance">{{ where }}</span>
    </div>
    <SparkLine class="[grid-area:trend]" :points="app.latency_24h" :label="`${app.app} response time`" :format="millis" :outages="app.outages_24h" />
    <div class="text-right [grid-area:now]">
      <b class="text-18 font-[650]">{{ app.up ? millis(app.latency_s) : "down" }}</b>
      <span class="block text-12 text-ink-2">response now</span>
    </div>
    <div class="flex flex-col gap-1.5 [grid-area:facts]">
    <div class="flex flex-wrap gap-1.5">
      <FactPill v-if="app.uptime_24h != null" label="24 h" :value="percent(app.uptime_24h, 2)" :tone="uptimeTone(app.uptime_24h)" />
      <FactPill v-if="app.availability_28d != null" label="28 d" :value="percent(app.availability_28d, 2)" :tone="budget?.tone">
        <template v-if="budget">
          <MeterBar class="w-11" thin :ratio="Math.max(0, budget.left)" :tone="budget.meter" :label="`Error budget left: ${budget.text}`" />
          <span>{{ budget.text }}</span>
        </template>
      </FactPill>
      <FactPill v-if="cert" label="cert" :value="cert.text" :tone="cert.tone" />
      <FactPill v-if="app.commits_behind" label="behind main by" :value="`${app.commits_behind} commits`" tone="warn" />
      <FactPill v-else-if="app.commits_behind === 0" label="version" value="current" />
      <FactPill v-else-if="app.version_unknown" label="version" :value="`unknown (${app.version_unknown})`" tone="warn" />
      <FactPill v-if="app.status_code != null && app.status_code !== 200" label="HTTP" :value="app.status_code ? String(app.status_code) : 'no answer'" tone="bad" />
    </div>
    <div v-if="site" class="flex flex-wrap items-center gap-1.5">
      <a href="#traffic" class="inline-flex items-center gap-1 pr-0.5 text-12 text-ink-2 no-underline hover:text-link" title="More on the Traffic page">
        <Globe :size="13" :stroke-width="1.75" aria-hidden="true" /> Website, 24 h
      </a>
      <FactPill label="Page views" :value="site.views.toLocaleString()" />
      <FactPill label="Visitors / day" :value="site.visitors_per_day.toLocaleString()" />
      <FactPill label="Server errors" :value="percent(site.error_ratio, 1)" :tone="errorTone(site)" />
    </div>
    </div>
  </li>
</template>
