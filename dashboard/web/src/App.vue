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
import { pageTitle, usePage } from "./composables/usePage";
import { hideTooltip } from "./composables/useTooltip";
import { ago } from "./format";
import { needsLook } from "./model/status";

const { state, failed, loading, refresh } = useDashboardState();
const { page } = usePage();
// The chat and the feed read best as one column, like a chat app.
const narrow = computed(() => page.value === "chat" || page.value === "feed");
// Traffic, the chat and the feed load their own data; the rest need the state.
const ownData = computed(() => ["traffic", "chat", "feed"].includes(page.value));
const now = useNow();

const updated = computed(() => {
  if (!state.value) return failed.value ? "Can't reach the dashboard" : "Loading…";
  return `${failed.value ? "Refresh failed · " : ""}Updated ${ago(now.value - state.value.generated_at)}`;
});

// The tab title counts what needs a look, so a pinned tab says it at a glance.
watchEffect(() => {
  const count = state.value ? needsLook(state.value) : 0;
  const host = state.value?.host_label ?? "server";
  const title = `${pageTitle(page.value)} · Fern · ${host}`;
  document.title = count ? `(${count}) ${title}` : title;
});

onMounted(() => window.addEventListener("scroll", hideTooltip, { passive: true }));
onUnmounted(() => window.removeEventListener("scroll", hideTooltip));
</script>

<template>
  <SideNav :current="page" />
  <div class="min-w-0 pb-[calc(64px+env(safe-area-inset-bottom))] lg:pb-0 lg:pl-19">
    <AppHeader :state="state" :updated="updated" :loading="loading" :title="pageTitle(page)" @refresh="refresh" />
    <main
      class="mx-auto flex min-w-0 flex-col gap-3.5 px-3 pt-3.5 pb-7 transition-opacity duration-200 sm:gap-4.5 sm:px-5 sm:pt-5 sm:pb-9 lg:px-6.5 lg:pt-5.5 lg:pb-10"
      :class="[narrow ? 'max-w-240' : 'max-w-400', { 'opacity-75': loading && !!state && !ownData }]"
    >
      <!-- One page at a time (composables/usePage.ts); a page's data refreshes only while it's open. -->
      <TrafficSection v-if="page === 'traffic'" />
      <ChatSection v-else-if="page === 'chat'" />
      <AlertFeed v-else-if="page === 'feed'" />
      <template v-else-if="state">
        <template v-if="page === 'now'">
          <HeroStatus :state="state" />
          <StatTiles :state="state" />
          <FiringAlerts :state="state" />
        </template>
        <AppsList v-else-if="page === 'apps'" :apps="state.apps" :error="state.errors.apps" />
        <template v-else-if="page === 'server'">
          <ServerCard :state="state" />
          <ContainerGroups :containers="state.containers" />
          <div class="grid grid-cols-[minmax(0,1fr)] gap-3.5 sm:grid-cols-2 sm:gap-4.5">
            <ServiceChips :units="state.units" :failed="state.failed_units" />
            <PipelineChecks :checks="state.pipeline" />
          </div>
        </template>
      </template>
      <p v-else-if="failed" class="error-banner">Can't load the dashboard's data. Retrying every 30 seconds.</p>
      <p v-else class="empty">Loading…</p>
    </main>
  </div>
  <TooltipLayer />
</template>
