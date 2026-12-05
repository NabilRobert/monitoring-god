<script setup lang="ts">
import { CircleCheck, OctagonAlert, TriangleAlert } from "@lucide/vue";
import { computed } from "vue";
import { appsUp, headline, headlineFacts, OVERALL_WORD } from "../model/status";
import type { Overall, State } from "../types";
import RingGauge from "./ui/RingGauge.vue";

// The one headline: is anything wrong, and what. The ring beside it is how
// many of the apps answer their probe right now.
const props = defineProps<{ state: State }>();

const ICON: Record<Overall, typeof CircleCheck> = { ok: CircleCheck, warning: TriangleAlert, critical: OctagonAlert };
// Indigo when all is well, warmer when it needs a look (tokens.css).
const BACKGROUND: Record<Overall, string> = {
  ok: "bg-[image:var(--hero)]",
  warning: "bg-[image:var(--hero-warning)]",
  critical: "bg-[image:var(--hero-critical)]",
};

const up = computed(() => appsUp(props.state));
</script>

<template>
  <div
    class="relative flex items-center justify-between gap-4 overflow-hidden rounded-card p-5 text-hero-ink shadow-card [--ring-caption:var(--color-hero-ink-2)] [--ring-fill:#ffffff] [--ring-track:rgba(255,255,255,0.18)] sm:px-7 sm:py-6"
    :class="BACKGROUND[state.overall]"
  >
    <!-- A soft light in the corner, like a glassy card. -->
    <div class="pointer-events-none absolute -top-32.5 -right-22.5 size-85 rounded-full bg-[radial-gradient(circle,rgba(255,255,255,0.16),transparent_65%)]" aria-hidden="true" />
    <div class="relative z-1 flex min-w-0 flex-col gap-2">
      <span class="inline-flex items-center gap-1.5 self-start rounded-full bg-white/16 py-1 pr-2.5 pl-2 text-12 font-[650] tracking-[0.02em]">
        <component :is="ICON[state.overall]" :size="15" aria-hidden="true" />{{ OVERALL_WORD[state.overall] }}
      </span>
      <h2 id="hero-title" class="text-24 leading-[1.15] font-bold sm:text-30">{{ headline(state) }}</h2>
      <p class="text-13 text-hero-ink-2">{{ headlineFacts(state).join(" · ") }}</p>
    </div>
    <RingGauge
      v-if="state.apps.length"
      class="z-1"
      :ratio="up / state.apps.length"
      :value="`${up}/${state.apps.length}`"
      caption="apps up"
      label="Apps answering"
      :size="112"
      :stroke="10"
    />
  </div>
</template>
