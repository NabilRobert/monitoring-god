<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { countryName } from "../../format";
import { HEIGHT, SHAPES, WIDTH } from "../../geo/worldShapes";
import type { TrafficCountry } from "../../types";

// Page views by country, one lavender ramp from dim to bright; countries
// with none stay the empty color. A log scale, so one busy country doesn't
// wash the rest out. The country list beside it is the same data as text.
const props = defineProps<{ countries: TrafficCountry[] }>();

const views = computed(() => new Map(props.countries.map((c) => [c.country, c.views])));
const peak = computed(() => Math.max(1, ...props.countries.map((c) => c.views)));

function share(v: number): number {
  return Math.log1p(v) / Math.log1p(peak.value);
}

function fill(code: string): string | undefined {
  const v = views.value.get(code);
  if (!v) return undefined;
  const pct = Math.round(15 + share(v) * 85);
  return `color-mix(in oklab, var(--map-high) ${pct}%, var(--map-low))`;
}

function tip(code: string, e: PointerEvent): void {
  const v = views.value.get(code) ?? 0;
  showTooltip(e.clientX, e.clientY - 8, `${v.toLocaleString()} page ${v === 1 ? "view" : "views"}`, [{ text: countryName(code) }]);
}

const summary = computed(() => {
  const top = props.countries.slice(0, 3).map((c) => `${countryName(c.country)} ${c.views}`);
  return top.length ? `Page views by country. Most: ${top.join(", ")}.` : "Page views by country: none yet.";
});
</script>

<template>
  <figure class="map">
    <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" :aria-label="summary">
      <path
        v-for="s in SHAPES"
        :key="s.key"
        :d="s.d"
        :class="{ seen: views.has(s.code) }"
        :style="{ fill: fill(s.code) }"
        @pointermove="views.has(s.code) && tip(s.code, $event)"
        @pointerleave="hideTooltip"
      />
    </svg>
    <figcaption class="legend">
      <span>fewer</span>
      <i aria-hidden="true" />
      <span>more page views</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.map { margin: 0; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
svg { display: block; width: 100%; height: auto; }
path { fill: var(--map-empty); stroke: var(--map-edge); stroke-width: 0.6; transition: filter 0.12s; }
path.seen { cursor: pointer; }
path.seen:hover { filter: brightness(1.18); }
.legend { display: flex; align-items: center; gap: 8px; font-size: 0.6875rem; color: var(--ink-2); }
.legend i {
  width: 120px; height: 8px; border-radius: 999px;
  background: linear-gradient(90deg, color-mix(in oklab, var(--map-high) 15%, var(--map-low)), var(--map-high));
}
@media (forced-colors: active) { path { forced-color-adjust: none; } }
</style>
