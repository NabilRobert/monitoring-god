<script setup lang="ts">
import { AppWindow, Globe } from "@lucide/vue";
import { computed } from "vue";
import { useTraffic } from "../composables/useTraffic";
import { otherSites, siteFor } from "../model/apps";
import type { AppProbe } from "../types";
import AppRow from "./AppRow.vue";
import TrafficSiteRow from "./TrafficSiteRow.vue";
import CardSection from "./ui/CardSection.vue";

// The Apps page: each probed app with its website's last 24 h, then the
// websites the front Caddy serves that no probe covers. The Traffic page
// shows the same sites with the map, the countries and the top pages.
const props = defineProps<{ apps: AppProbe[]; error?: string }>();

const { traffic, failed } = useTraffic("24h");
const sites = computed(() => (traffic.value && !traffic.value.error ? traffic.value.sites : []));
const others = computed(() => otherSites(props.apps, sites.value));
</script>

<template>
  <CardSection title="Apps" title-id="apps-title" :icon="AppWindow" hint="probed every 30 s · 24 h response time">
    <p v-if="error" class="error-banner">Couldn't read the probes ({{ error }}).</p>
    <p v-else-if="!apps.length" class="empty">No apps are probed yet: add them to deploy/targets/apps.yml.</p>
    <ul v-else>
      <AppRow v-for="a in apps" :key="a.instance" :app="a" :site="siteFor(a, sites)" />
    </ul>
  </CardSection>
  <CardSection title="Websites" title-id="websites-title" :icon="Globe" hint="served by the front Caddy, not probed · last 24 h">
    <p v-if="traffic?.error" class="error-banner">Couldn't read the traffic counts ({{ traffic.error }}).</p>
    <p v-else-if="failed && !traffic" class="error-banner">Can't load the traffic. Retrying every minute.</p>
    <p v-else-if="traffic && !others.length" class="empty">Every website the front Caddy serves is a probed app above.</p>
    <template v-else-if="traffic">
      <ul class="grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
        <TrafficSiteRow v-for="s in others" :key="s.site" :site="s" :step-s="traffic.step_s ?? 3600" />
      </ul>
      <p class="hint">No uptime check covers these: to probe one, add it to deploy/targets/apps.yml.</p>
    </template>
  </CardSection>
</template>
