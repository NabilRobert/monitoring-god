<script setup lang="ts">
import { computed } from "vue";
import { plural } from "../format";
import type { State } from "../types";

// The one headline: is anything wrong, and what.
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

const subtitle = computed(() => {
  const s = props.state;
  const down = s.pipeline.filter((p) => !p.ok).length;
  return [
    `${s.apps.filter((a) => a.up).length} of ${s.apps.length} apps up`,
    `${s.containers.filter((c) => c.state === "running").length} of ${s.containers.length} containers running`,
    down ? `${plural(down, "monitoring part")} down` : "monitoring healthy",
  ].join(" · ");
});

const icon = computed(() => ({ ok: "✓", warning: "!", critical: "!" })[props.state.overall]);
</script>

<template>
  <div class="hero" :class="state.overall">
    <span class="icon" aria-hidden="true">{{ icon }}</span>
    <div>
      <h1 id="hero-title">{{ title }}</h1>
      <p>{{ subtitle }}</p>
    </div>
  </div>
</template>

<style scoped>
.hero { display: flex; gap: 14px; align-items: center; padding: 18px; background: var(--surface); border-radius: var(--radius); box-shadow: var(--shadow); }
.icon { width: 48px; height: 48px; border-radius: 50%; flex: none; display: grid; place-items: center; font-size: 1.5rem; font-weight: 700; }
.ok .icon { background: var(--good-wash); color: var(--good-ink); }
.warning .icon { background: var(--warning-wash); color: var(--warning-ink); }
.critical .icon { background: var(--critical-wash); color: var(--critical-ink); }
h1 { font-size: 1.375rem; line-height: 1.2; }
p { margin: 4px 0 0; color: var(--ink-2); font-size: 0.875rem; }
@media (min-width: 720px) { h1 { font-size: 1.625rem; } }
</style>
