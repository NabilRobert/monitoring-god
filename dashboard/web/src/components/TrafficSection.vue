<script setup lang="ts">
import { Globe } from "@lucide/vue";
import { computed, defineAsyncComponent } from "vue";
import { useTraffic } from "../composables/useTraffic";
import { ago, countryName } from "../format";
import TrafficSiteRow from "./TrafficSiteRow.vue";
import CardSection from "./ui/CardSection.vue";
import RangeSwitch from "./ui/RangeSwitch.vue";
import TopList from "./ui/TopList.vue";

// The map's shapes are a separate chunk, loaded when traffic first shows.
const WorldMap = defineAsyncComponent(() => import("./ui/WorldMap.vue"));
const COUNTRIES_LISTED = 8;

const { range, traffic, failed } = useTraffic();

/** "🇮🇩 Indonesia" from a country code; Cloudflare's unknowns as a globe. */
function flagged(code: string): string {
  if (!/^[A-Z]{2}$/.test(code) || code === "XX" || code === "T1") return `🌐 ${countryName(code)}`;
  const flag = String.fromCodePoint(...[...code].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));
  return `${flag} ${countryName(code)}`;
}

const pages = computed(() =>
  (traffic.value?.top_pages ?? []).map((p) => ({ key: `${p.site}${p.path}`, sub: p.site, label: p.path, value: p.views })),
);
const countries = computed(() =>
  (traffic.value?.countries ?? []).slice(0, COUNTRIES_LISTED).map((c) => ({ key: c.country, label: flagged(c.country), value: c.views })),
);
const totalViews = computed(() => (traffic.value?.sites ?? []).reduce((n, s) => n + s.views, 0));
const hint = computed(() => {
  const age = traffic.value?.last_request_age_s;
  return age == null ? "people only" : `people only · last request ${ago(age)}`;
});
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
      <div class="world">
        <div class="map-wrap">
          <div class="total">
            <b>{{ totalViews.toLocaleString() }}</b>
            <span>page {{ totalViews === 1 ? "view" : "views" }} on {{ traffic.sites.length }} {{ traffic.sites.length === 1 ? "site" : "sites" }}</span>
          </div>
          <WorldMap :countries="traffic.countries" />
        </div>
        <TopList v-if="countries.length" class="countries" title="Countries" :rows="countries" unit="page views" />
      </div>
      <ul class="sites">
        <TrafficSiteRow v-for="s in traffic.sites" :key="s.site" :site="s" :step-s="traffic.step_s ?? 86400" />
      </ul>
      <TopList v-if="pages.length" class="pages" title="Top pages" :rows="pages" unit="page views" />
    </template>
  </CardSection>
</template>

<style scoped>
.world { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.map-wrap { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.total { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.total b { font-size: 1.75rem; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.total span { color: var(--ink-2); font-size: 0.8125rem; }
.countries, .pages { background: var(--surface-2); border-radius: var(--radius-sm); padding: 14px 16px; }
.sites { display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 900px) {
  .world { grid-template-columns: minmax(0, 1fr) 260px; align-items: start; }
  .sites { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
