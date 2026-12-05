<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { countryName } from "../../format";
import { HEIGHT, SHAPES, WIDTH } from "../../geo/worldShapes";
import { rampPercent } from "../../model/charts";
import type { TrafficCountry } from "../../types";

// Page views by country, one lavender ramp from dim to bright; countries
// with none stay the empty color. The country list beside it is the same
// data as text.
const props = defineProps<{ countries: TrafficCountry[] }>();

const views = computed(() => new Map(props.countries.map((c) => [c.country, c.views])));
const peak = computed(() => Math.max(1, ...props.countries.map((c) => c.views)));

function fill(code: string): string | undefined {
  const v = views.value.get(code);
  return v ? `color-mix(in oklab, var(--color-map-high) ${rampPercent(v, peak.value)}%, var(--color-map-low))` : undefined;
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
  <figure class="m-0 flex min-w-0 flex-col gap-2.5">
    <svg class="block h-auto w-full" :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" role="img" :aria-label="summary">
      <path
        v-for="s in SHAPES"
        :key="s.key"
        :d="s.d"
        class="fill-map-empty stroke-map-edge stroke-[0.6] transition-[filter] duration-120 forced-colors:forced-color-adjust-none"
        :class="{ 'cursor-pointer hover:brightness-[1.18]': views.has(s.code) }"
        :style="{ fill: fill(s.code) }"
        @pointermove="views.has(s.code) && tip(s.code, $event)"
        @pointerleave="hideTooltip"
      />
    </svg>
    <figcaption class="flex items-center gap-2 text-11 text-ink-2">
      <span>fewer</span>
      <i class="h-2 w-30 rounded-full bg-linear-to-r from-[color-mix(in_oklab,var(--color-map-high)_15%,var(--color-map-low))] to-map-high" aria-hidden="true" />
      <span>more page views</span>
    </figcaption>
  </figure>
</template>
