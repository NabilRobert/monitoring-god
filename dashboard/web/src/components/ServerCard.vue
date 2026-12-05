<script setup lang="ts">
import { Server } from "@lucide/vue";
import { computed } from "vue";
import { ago, duration } from "../format";
import { hostRings } from "../model/host";
import type { State } from "../types";
import CardSection from "./ui/CardSection.vue";
import FactPill from "./ui/FactPill.vue";
import RingGauge from "./ui/RingGauge.vue";
import SparkLine from "./ui/SparkLine.vue";

const props = defineProps<{ state: State }>();

const rings = computed(() => hostRings(props.state));
const oomKills = computed(() => props.state.host.oom_kills_24h ?? 0);
const metricsStale = computed(() => (props.state.host.metrics_age_s ?? Infinity) > 120);
</script>

<template>
  <CardSection title="Server" title-id="server-title" :icon="Server" :hint="state.server.uptime_s ? `up ${duration(state.server.uptime_s)}` : ''">
    <p v-if="state.errors.host" class="error-banner">Couldn't read host metrics ({{ state.errors.host }}).</p>
    <template v-else>
      <ul class="grid grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-3.5">
        <li v-for="r in rings" :key="r.label" class="flex min-w-0 flex-col items-center gap-2.5 rounded-inner bg-surface-2 px-3 pt-4 pb-3">
          <RingGauge :ratio="r.ratio" :value="r.value" :caption="r.caption" :label="r.label" :level="r.level" />
          <div class="flex flex-col items-center gap-px text-center">
            <b class="text-14">{{ r.label }}</b>
            <span class="text-12 text-ink-2">{{ r.detail }}</span>
          </div>
          <SparkLine v-if="r.trend" :points="r.trend" :label="`${r.label}, 24 h`" :format="r.format" :max="r.max" :height="28" />
        </li>
      </ul>
      <div class="flex flex-wrap gap-1.5">
        <FactPill label="OOM kills, 24 h" :value="String(Math.round(oomKills))" :tone="oomKills > 0 ? 'bad' : ''" />
        <FactPill v-if="state.server.reboot_required" label="reboot" value="needed" tone="warn" />
        <FactPill label="metrics" :value="ago(state.host.metrics_age_s)" :tone="metricsStale ? 'bad' : ''" />
      </div>
    </template>
  </CardSection>
</template>
