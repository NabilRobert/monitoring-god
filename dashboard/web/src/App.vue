<script setup lang="ts">
import { computed, onMounted, onUnmounted, watchEffect } from "vue";
import AlertFeed from "./components/AlertFeed.vue";
import AppHeader from "./components/AppHeader.vue";
import AppsList from "./components/AppsList.vue";
import ChatSection from "./components/ChatSection.vue";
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
import { needsLook } from "./model/status";

const { state, failed, loading, refresh } = useDashboardState();
const now = useNow();

const updated = computed(() => {
  if (!state.value) return failed.value ? "Can't reach the dashboard" : "Loading…";
  return `${failed.value ? "Refresh failed · " : ""}Updated ${ago(now.value - state.value.generated_at)}`;
});

// The tab title counts what needs a look, so a pinned tab says it at a glance.
watchEffect(() => {
  const count = state.value ? needsLook(state.value) : 0;
  const host = state.value?.host_label ?? "server";
  document.title = count ? `(${count}) Fern · ${host}` : `Fern · ${host}`;
});

onMounted(() => window.addEventListener("scroll", hideTooltip, { passive: true }));
onUnmounted(() => window.removeEventListener("scroll", hideTooltip));
</script>

<template>
  <SideNav :ready="!!state" />
  <div class="min-w-0 pb-[calc(64px+env(safe-area-inset-bottom))] lg:pb-0 lg:pl-19">
    <AppHeader :state="state" :updated="updated" :loading="loading" @refresh="refresh" />
    <main
      class="mx-auto grid max-w-400 grid-cols-[minmax(0,1fr)] gap-3.5 px-3 pt-3.5 pb-7 transition-opacity duration-200 sm:gap-4.5 sm:px-5 sm:pt-5 sm:pb-9 lg:px-6.5 lg:pt-5.5 lg:pb-10 xl:grid-cols-[minmax(0,1fr)_minmax(380px,420px)] xl:items-start"
      :class="{ 'opacity-75': loading && !!state }"
    >
      <div class="flex min-w-0 flex-col gap-3.5 sm:gap-4.5">
        <section id="now" class="flex min-w-0 flex-col gap-3.5 sm:gap-4.5" aria-labelledby="hero-title">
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
          <section id="server" class="flex min-w-0 flex-col gap-3.5 sm:gap-4.5" aria-labelledby="server-title">
            <ServerCard :state="state" />
            <ContainerGroups :containers="state.containers" />
            <div class="grid grid-cols-[minmax(0,1fr)] gap-3.5 sm:grid-cols-2 sm:gap-4.5">
              <ServiceChips :units="state.units" :failed="state.failed_units" />
              <PipelineChecks :checks="state.pipeline" />
            </div>
          </section>
        </template>
        <ChatSection id="chat" />
      </div>
      <!-- The feed becomes a side panel, like a chat pane beside the dashboard. -->
      <aside class="xl:sticky xl:top-21.5">
        <AlertFeed id="feed" />
      </aside>
    </main>
  </div>
  <TooltipLayer />
</template>
