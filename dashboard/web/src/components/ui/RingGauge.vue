<script setup lang="ts">
import { computed } from "vue";
import type { Level } from "../../format";

// One share of a whole as a ring, its value in the middle. Past a threshold
// the ring takes the status color, and the parent puts the word ("high")
// in the caption, so color never says it alone. Colors come from
// --ring-fill and --ring-track, so a parent can set them.
const props = withDefaults(
  defineProps<{ ratio: number | null; value: string; caption?: string; label: string; level?: Level; size?: number; stroke?: number }>(),
  { caption: "", level: "", size: 116, stroke: 10 },
);

const r = computed(() => (props.size - props.stroke) / 2);
const circumference = computed(() => 2 * Math.PI * r.value);
const dash = computed(() => {
  const share = Math.min(1, Math.max(0, props.ratio ?? 0));
  // A sliver still shows for a tiny share: a rounded cap needs some length.
  const drawn = share > 0 ? Math.max(share * circumference.value, props.stroke * 0.6) : 0;
  return `${drawn} ${circumference.value}`;
});
</script>

<template>
  <figure class="ring" :class="level" role="img" :aria-label="`${label}: ${value}${caption ? `, ${caption}` : ''}`" :style="{ width: `${size}px` }">
    <svg :viewBox="`0 0 ${size} ${size}`" :width="size" :height="size" aria-hidden="true">
      <circle class="track" :cx="size / 2" :cy="size / 2" :r="r" :stroke-width="stroke" />
      <circle
        v-if="ratio"
        class="fill"
        :cx="size / 2"
        :cy="size / 2"
        :r="r"
        :stroke-width="stroke"
        :stroke-dasharray="dash"
        :transform="`rotate(-90 ${size / 2} ${size / 2})`"
      />
    </svg>
    <figcaption aria-hidden="true">
      <b>{{ value }}</b>
      <span v-if="caption">{{ caption }}</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.ring { position: relative; margin: 0; flex: none; aspect-ratio: 1; }
svg { display: block; width: 100%; height: auto; }
circle { fill: none; }
.track { stroke: var(--ring-track, var(--track)); }
.fill { stroke: var(--ring-fill, var(--accent)); stroke-linecap: round; transition: stroke-dasharray 0.6s ease; }
.warning .fill { stroke: var(--warning); }
.critical .fill { stroke: var(--critical); }
figcaption {
  position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; line-height: 1.15; padding: 0 14%;
}
b { font-size: 1.25rem; font-weight: 700; font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }
span { font-size: 0.6875rem; color: var(--ring-caption, var(--ink-2)); margin-top: 2px; }
@media (forced-colors: active) { .fill { forced-color-adjust: none; } }
</style>
