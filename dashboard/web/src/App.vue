<script setup lang="ts">
import { computed, onMounted, onUnmounted, watchEffect } from "vue";
import AlertFeed from "./components/AlertFeed.vue";
import AppHeader from "./components/AppHeader.vue";
import AppsList from "./components/AppsList.vue";
import ContainerGroups from "./components/ContainerGroups.vue";
import FiringAlerts from "./components/FiringAlerts.vue";
import HeroStatus from "./components/HeroStatus.vue";
import PipelineChecks from "./components/PipelineChecks.vue";
import ServerCard from "./components/ServerCard.vue";
import ServiceChips from "./components/ServiceChips.vue";
import SideNav from "./components/SideNav.vue";
import StatTiles from "./components/StatTiles.vue";
import TrafficSection from "./components/TrafficSection.vue";
import TooltipLayer from "./components/ui/TooltipLayer.vue";
import { useDashboardState } from "./composables/useDashboardState";
import { useNow } from "./composables/useNow";
import { hideTooltip } from "./composables/useTooltip";
import { ago } from "./format";

const { state, failed, loading, refresh } = useDashboardState();
const now = useNow();

const updated = computed(() => {
  if (!state.value) return failed.value ? "Can't reach the dashboard" : "Loading…";
  return `${failed.value ? "Refresh failed · " : ""}Updated ${ago(now.value - state.value.generated_at)}`;
});

// The tab title counts what needs a look, so a pinned tab says it at a glance.
watchEffect(() => {
  const s = state.value;
  const count = s ? s.firing.filter((a) => !a.muted).length + s.notes.length : 0;
  const host = s?.host_label ?? "server";
  document.title = count ? `(${count}) Fern · ${host}` : `Fern · ${host}`;
});

onMounted(() => window.addEventListener("scroll", hideTooltip, { passive: true }));
onUnmounted(() => window.removeEventListener("scroll", hideTooltip));
</script>

<template>
  <SideNav :ready="!!state" />
  <div class="shell">
    <AppHeader :state="state" :updated="updated" :loading="loading" @refresh="refresh" />
    <main class="layout" :class="{ refreshing: loading && !!state }">
      <div class="col">
        <section id="now" class="block" aria-labelledby="hero-title">
          <template v-if="state">
            <HeroStatus :state="state" />
            <StatTiles :state="state" />
            <FiringAlerts :state="state" />
          </template>
          <p v-else-if="failed" class="error-banner">Can't load the dashboard's data. Retrying every 30 seconds.</p>
        </section>
        <template v-if="state">
          <AppsList id="apps" :apps="state.apps" :error="state.errors.apps" />
          <TrafficSection id="traffic" />
          <section id="server" class="block" aria-labelledby="server-title">
            <ServerCard :state="state" />
            <ContainerGroups :containers="state.containers" />
            <div class="split">
              <ServiceChips :units="state.units" :failed="state.failed_units" />
              <PipelineChecks :checks="state.pipeline" />
            </div>
          </section>
        </template>
      </div>
      <aside class="side">
        <AlertFeed id="feed" />
      </aside>
    </main>
  </div>
  <TooltipLayer />
</template>

<style scoped>
.shell { min-width: 0; padding-bottom: calc(64px + env(safe-area-inset-bottom)); }
.layout {
  max-width: 1600px; margin: 0 auto; padding: 14px 12px 28px;
  display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr);
  transition: opacity 0.2s;
}
.refreshing { opacity: 0.75; }
.col, .block { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.split { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 720px) {
  .layout { padding: 20px 20px 36px; gap: 18px; }
  .col, .block { gap: 18px; }
  .split { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
}
@media (min-width: 1024px) {
  .shell { padding-left: 76px; padding-bottom: 0; }
  .layout { padding: 22px 26px 40px; }
}
/* The feed becomes a side panel, like a chat pane beside the dashboard. */
@media (min-width: 1320px) {
  .layout { grid-template-columns: minmax(0, 1fr) minmax(380px, 420px); align-items: start; }
  .side { position: sticky; top: 86px; }
}
</style>
