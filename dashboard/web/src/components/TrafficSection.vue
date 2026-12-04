<script setup lang="ts">
import { computed } from "vue";
import { useTraffic } from "../composables/useTraffic";
import { ago } from "../format";
import TrafficSiteRow from "./TrafficSiteRow.vue";
import CardSection from "./ui/CardSection.vue";
import RangeSwitch from "./ui/RangeSwitch.vue";
import TopList from "./ui/TopList.vue";

const { range, traffic, failed } = useTraffic();

/** "🇮🇩 ID" from a country code; Cloudflare's unknowns as a globe. */
function flag(code: string): string {
  if (!/^[A-Z]{2}$/.test(code)) return "🌐 Unknown";
  const flagEmoji = String.fromCodePoint(...[...code].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));
  return `${flagEmoji} ${code}`;
}

const pages = computed(() =>
  (traffic.value?.top_pages ?? []).map((p) => ({ key: `${p.site}${p.path}`, sub: p.site, label: p.path, value: p.views })),
);
const countries = computed(() =>
  (traffic.value?.countries ?? []).map((c) => ({ key: c.country, label: flag(c.country), value: c.views })),
);
const hint = computed(() => {
  const age = traffic.value?.last_request_age_s;
  return age == null ? "people only · from the front Caddy's log" : `people only · last request ${ago(age)}`;
});
</script>

<template>
  <CardSection title="Traffic" title-id="traffic-title" :hint="hint">
    <RangeSwitch v-model="range" name="traffic-range" />
    <p v-if="traffic?.error" class="error-banner">Couldn't read the traffic counts ({{ traffic.error }}).</p>
    <p v-else-if="failed && !traffic" class="error-banner">Can't load the traffic. Retrying every minute.</p>
    <p v-else-if="traffic && !traffic.sites.length" class="empty">
      No requests counted in this range yet. They come from the front Caddy's access log (ADR-015).
    </p>
    <template v-else-if="traffic">
      <ul class="sites">
        <TrafficSiteRow v-for="s in traffic.sites" :key="s.site" :site="s" :step-s="traffic.step_s ?? 86400" />
      </ul>
      <div class="lists">
        <TopList v-if="pages.length" title="Top pages" :rows="pages" unit="page views" />
        <TopList v-if="countries.length" title="Countries (Cloudflare sites)" :rows="countries" unit="page views" />
      </div>
    </template>
  </CardSection>
</template>

<style scoped>
.sites { display: flex; flex-direction: column; }
.lists { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); padding-top: 12px; border-top: 1px solid var(--line); }
@media (min-width: 720px) { .lists { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
