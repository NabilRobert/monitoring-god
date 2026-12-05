<script setup lang="ts">
import { computed } from "vue";
import type { Level } from "../../format";
import { ringDash } from "../../model/charts";

// One share of a whole as a ring, its value in the middle. Past a threshold
// the ring takes the status color, and the parent puts the word ("high")
// in the caption, so color never says it alone. Colors come from
// --ring-fill, --ring-track and --ring-caption, so a parent can set them.
const props = withDefaults(
  defineProps<{ ratio: number | null; value: string; caption?: string; label: string; level?: Level; size?: number; stroke?: number }>(),
  { caption: "", level: "", size: 116, stroke: 10 },
);

const r = computed(() => (props.size - props.stroke) / 2);
const dash = computed(() => ringDash(props.ratio, r.value, props.stroke));

const FILL: Record<Level, string> = {
  "": "stroke-[color:var(--ring-fill,var(--color-accent))]",
  warning: "stroke-warning",
  critical: "stroke-critical",
};
</script>

<template>
  <figure class="relative m-0 aspect-square flex-none" role="img" :aria-label="`${label}: ${value}${caption ? `, ${caption}` : ''}`" :style="{ width: `${size}px` }">
    <svg class="block h-auto w-full" :viewBox="`0 0 ${size} ${size}`" :width="size" :height="size" aria-hidden="true">
      <circle class="fill-none stroke-[color:var(--ring-track,var(--color-track))]" :cx="size / 2" :cy="size / 2" :r="r" :stroke-width="stroke" />
      <circle
        v-if="ratio"
        class="fill-none transition-[stroke-dasharray] duration-600 ease-[ease] [stroke-linecap:round] forced-colors:forced-color-adjust-none"
        :class="FILL[level]"
        :cx="size / 2"
        :cy="size / 2"
        :r="r"
        :stroke-width="stroke"
        :stroke-dasharray="dash"
        :transform="`rotate(-90 ${size / 2} ${size / 2})`"
      />
    </svg>
    <figcaption class="absolute inset-0 flex flex-col items-center justify-center px-[14%] text-center leading-[1.15]" aria-hidden="true">
      <b class="text-20 font-bold tracking-[-0.02em] tabular-nums">{{ value }}</b>
      <span v-if="caption" class="mt-0.5 text-11 text-[color:var(--ring-caption,var(--color-ink-2))]">{{ caption }}</span>
    </figcaption>
  </figure>
</template>
