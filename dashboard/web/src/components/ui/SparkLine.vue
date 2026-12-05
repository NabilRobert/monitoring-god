<script setup lang="ts">
import { computed, ref } from "vue";
import { useElementWidth } from "../../composables/useElementWidth";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { wib } from "../../format";
import { nearestPoint, SPARK_PAD, sparkGeometry, sparkSummary } from "../../model/charts";
import type { Point } from "../../types";

// One series over 24 h: a 2px line on a 10% wash, an end dot, and a
// crosshair that snaps to the nearest point (pointer or arrow keys).
const props = withDefaults(
  defineProps<{
    points: Point[];
    label: string;
    format: (v: number) => string;
    /** Times (s) whose probes failed: drawn as ticks under the line. */
    outages?: number[];
    height?: number;
    /** A fixed top for the scale (1 for ratios); otherwise the data's peak. */
    max?: number;
  }>(),
  { outages: () => [], height: 40, max: undefined },
);

const wrap = ref<HTMLElement | null>(null);
const width = useElementWidth(wrap);
const active = ref<number | null>(null);

const geo = computed(() => sparkGeometry(props.points, width.value, props.height, props.max));
const summary = computed(() => sparkSummary(props.label, geo.value.values, props.format));

const marker = computed(() => {
  const p = props.points[active.value ?? props.points.length - 1];
  return p ? { cx: geo.value.x(p[0]), cy: geo.value.y(p[1]) } : null;
});

function show(i: number, clientX?: number) {
  const idx = Math.max(0, Math.min(props.points.length - 1, i));
  const p = props.points[idx];
  if (!p || !wrap.value) return;
  active.value = idx;
  const box = wrap.value.getBoundingClientRect();
  const failed = props.outages.some((t) => Math.abs(t - p[0]) < 1);
  showTooltip(clientX ?? box.left + geo.value.x(p[0]), box.top, props.format(p[1]), [
    { text: `${wib(p[0] * 1000)} WIB${failed ? " · a probe failed" : ""}` },
  ]);
}

function onPointer(e: PointerEvent) {
  const box = wrap.value!.getBoundingClientRect();
  show(nearestPoint(props.points, e.clientX - box.left, box.width), e.clientX);
}

function clear() {
  active.value = null;
  hideTooltip();
}

function onKey(e: KeyboardEvent) {
  const step = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
  if (!step) return;
  e.preventDefault();
  show((active.value ?? props.points.length - 1) + step);
}
</script>

<template>
  <div ref="wrap" class="w-full min-w-0">
    <p v-if="points.length < 2" class="grid h-10 items-center text-12 text-ink-2">No data in the last 24 h</p>
    <svg
      v-else
      class="block cursor-crosshair touch-pan-y overflow-visible"
      :viewBox="`0 0 ${geo.w} ${geo.h + 6}`"
      :width="geo.w"
      :height="geo.h + 6"
      tabindex="0"
      role="img"
      :aria-label="summary"
      @pointermove="onPointer"
      @pointerleave="clear"
      @focus="show(points.length - 1)"
      @blur="clear"
      @keydown="onKey"
    >
      <path class="fill-accent-wash" :d="geo.area" />
      <line class="stroke-axis stroke-1" :x1="SPARK_PAD" :x2="geo.w - SPARK_PAD" :y1="geo.h - 1.5" :y2="geo.h - 1.5" />
      <path class="fill-none stroke-accent stroke-2 [stroke-linecap:round] [stroke-linejoin:round]" :d="geo.line" />
      <rect
        v-for="t in outages"
        :key="t"
        class="fill-critical"
        :x="geo.x(t) - geo.step / 2"
        :y="geo.h + 1"
        :width="geo.step"
        height="4"
        rx="1"
      />
      <line v-if="active !== null && marker" class="stroke-ink-2 stroke-1" :x1="marker.cx" :x2="marker.cx" y1="2" :y2="geo.h" />
      <circle v-if="marker" class="fill-accent stroke-surface stroke-2" :cx="marker.cx" :cy="marker.cy" r="4" />
    </svg>
  </div>
</template>
