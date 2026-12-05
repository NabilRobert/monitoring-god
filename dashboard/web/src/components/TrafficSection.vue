<script setup lang="ts">
import { Globe } from "@lucide/vue";
import { computed, defineAsyncComponent } from "vue";
import { useTraffic } from "../composables/useTraffic";
import { topCountries, topPages, totalCaption, totalViews, trafficHint } from "../model/traffic";
import TrafficSiteRow from "./TrafficSiteRow.vue";
import CardSection from "./ui/CardSection.vue";
import RangeSwitch from "./ui/RangeSwitch.vue";
import TopList from "./ui/TopList.vue";

// The map's shapes are a separate chunk, loaded when traffic first shows.
const WorldMap = defineAsyncComponent(() => import("./ui/WorldMap.vue"));

const { range, traffic, failed } = useTraffic();

const pages = computed(() => (traffic.value ? topPages(traffic.value) : []));
const countries = computed(() => (traffic.value ? topCountries(traffic.value) : []));
const hint = computed(() => trafficHint(traffic.value));

const panel = "rounded-inner bg-surface-2 px-4 py-3.5";
</script>

<template>
  <CardSection title="Traffic" title-id="traffic-title" :icon="Globe" :hint="hint">
    <template #actions><RangeSwitch v-model="range" name="traffic-range" /></template>

    <p v-if="traffic?.error" class="error-banner">Couldn't read the traffic counts ({{ traffic.error }}).</p>
    <p v-else-if="failed && !traffic" class="error-banner">Can't load the traffic. Retrying every minute.</p>
    <p v-else-if="traffic && !traffic.sites.length" class="empty">
      No requests counted in this range yet. They come from the front Caddy's access log (ADR-015).
    </p>
    <template v-else-if="traffic">
      <div class="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-[minmax(0,1fr)_260px] md:items-start">
        <div class="flex min-w-0 flex-col gap-2">
          <div class="flex flex-wrap items-baseline gap-2">
            <b class="text-28 font-bold tracking-[-0.02em] tabular-nums">{{ totalViews(traffic).toLocaleString() }}</b>
            <span class="text-13 text-ink-2">{{ totalCaption(traffic) }}</span>
          </div>
          <WorldMap :countries="traffic.countries" />
        </div>
        <TopList v-if="countries.length" :class="panel" title="Countries" :rows="countries" unit="page views" />
      </div>
      <ul class="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
        <TrafficSiteRow v-for="s in traffic.sites" :key="s.site" :site="s" :step-s="traffic.step_s ?? 86400" />
      </ul>
      <TopList v-if="pages.length" :class="panel" title="Top pages" :rows="pages" unit="page views" />
    </template>
  </CardSection>
</template>
