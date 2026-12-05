<script setup lang="ts">
import { CircleCheck, OctagonAlert, TriangleAlert } from "@lucide/vue";
import { computed } from "vue";
import { plural } from "../format";
import type { State } from "../types";
import RingGauge from "./ui/RingGauge.vue";

// The one headline: is anything wrong, and what. The ring beside it is how
// many of the apps answer their probe right now.
const props = defineProps<{ state: State }>();

const title = computed(() => {
  const s = props.state;
  const live = s.firing.filter((a) => !a.muted);
  const pages = live.filter((a) => a.labels.severity === "page").length;
  if (s.overall === "critical") {
    if (pages) return `${plural(pages, "alert")} paging`;
    return `Monitoring problem: ${s.pipeline.filter((p) => !p.ok).map((p) => p.name).join(", ")}`;
  }
  if (s.overall === "warning") return `${plural(live.length + s.notes.length, "thing")} to look at`;
  return "All systems normal";
});

const facts = computed(() => {
  const s = props.state;
  const down = s.pipeline.filter((p) => !p.ok).length;
  return [
    `${s.containers.filter((c) => c.state === "running").length} of ${s.containers.length} containers running`,
    down ? `${plural(down, "monitoring part")} down` : "monitoring healthy",
  ];
});

const appsUp = computed(() => props.state.apps.filter((a) => a.up).length);
const badge = computed(
  () =>
    ({
      ok: { icon: CircleCheck, word: "Healthy" },
      warning: { icon: TriangleAlert, word: "Needs a look" },
      critical: { icon: OctagonAlert, word: "Urgent" },
    })[props.state.overall],
);
</script>

<template>
  <div class="hero" :class="state.overall">
    <div class="text">
      <span class="badge"><component :is="badge.icon" :size="15" aria-hidden="true" />{{ badge.word }}</span>
      <h2 id="hero-title">{{ title }}</h2>
      <p class="facts">{{ facts.join(" · ") }}</p>
    </div>
    <RingGauge
      v-if="state.apps.length"
      class="gauge"
      :ratio="appsUp / state.apps.length"
      :value="`${appsUp}/${state.apps.length}`"
      caption="apps up"
      label="Apps answering"
      :size="112"
      :stroke="10"
    />
  </div>
</template>

<style scoped>
.hero {
  position: relative; overflow: hidden; display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 20px; border-radius: var(--radius); background: var(--hero); color: var(--hero-ink); box-shadow: var(--shadow);
  --ring-track: rgba(255, 255, 255, 0.18); --ring-fill: #ffffff; --ring-caption: var(--hero-ink-2);
}
/* A soft light in the corner, like a glassy card. */
.hero::after {
  content: ""; position: absolute; right: -90px; top: -130px; width: 340px; height: 340px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.16), transparent 65%); pointer-events: none;
}
.warning { background: var(--hero-warning); }
.critical { background: var(--hero-critical); }
.text { display: flex; flex-direction: column; gap: 8px; min-width: 0; position: relative; z-index: 1; }
.badge {
  align-self: flex-start; display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px 4px 8px; border-radius: 999px;
  background: rgba(255, 255, 255, 0.16); font-size: 0.75rem; font-weight: 650; letter-spacing: 0.02em;
}
h2 { font-size: 1.5rem; line-height: 1.15; font-weight: 700; }
.facts { margin: 0; color: var(--hero-ink-2); font-size: 0.8125rem; }
.gauge { position: relative; z-index: 1; }
@media (min-width: 720px) { .hero { padding: 24px 28px; } h2 { font-size: 1.875rem; } }
</style>
