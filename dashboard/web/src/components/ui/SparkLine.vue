<script setup lang="ts">
import { computed, ref } from "vue";
import { useElementWidth } from "../../composables/useElementWidth";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { wib } from "../../format";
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

const PAD = 4;
const wrap = ref<HTMLElement | null>(null);
const width = useElementWidth(wrap);
const active = ref<number | null>(null);

const geo = computed(() => {
  const pts = props.points;
  const w = width.value;
  const h = props.height;
  const t0 = pts[0]?.[0] ?? 0;
  const t1 = pts[pts.length - 1]?.[0] ?? 1;
  const values = pts.map((p) => p[1]);
  const top = props.max ?? (Math.max(...values) * 1.1 || 1);
  const x = (t: number) => PAD + ((t - t0) / Math.max(1, t1 - t0)) * (w - PAD * 2);
  const y = (v: number) => h - 2 - (Math.min(v, top) / top) * (h - 8);
  // A gap in the data (a reboot, the stack down) breaks the line: drawing
  // across it would show values nobody measured.
  const interval = pts.length > 1 ? pts[1]![0] - pts[0]![0] : 1;
  const runs: Point[][] = [];
  pts.forEach((p, i) => {
    if (i === 0 || p[0] - pts[i - 1]![0] > interval * 1.5) runs.push([]);
    runs[runs.length - 1]!.push(p);
  });
  const xy = (p: Point) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`;
  const line = runs.map((run) => run.map((p, i) => `${i ? "L" : "M"}${xy(p)}`).join("")).join("");
  const area = runs
    .map((run) => {
      const first = run[0]!, last = run[run.length - 1]!;
      return `M${x(first[0]).toFixed(1)},${h - 2}${run.map((p) => `L${xy(p)}`).join("")}L${x(last[0]).toFixed(1)},${h - 2}Z`;
    })
    .join("");
  const step = Math.max(2, x(t0 + interval) - x(t0));
  return { w, h, x, y, line, area, step, t0, t1, values };
});

const summary = computed(() => {
  const v = geo.value.values;
  const last = v[v.length - 1] ?? 0;
  return `${props.label}: now ${props.format(last)}, lowest ${props.format(Math.min(...v))}, highest ${props.format(Math.max(...v))} in 24 h`;
});

const marker = computed(() => {
  const i = active.value ?? props.points.length - 1;
  const p = props.points[i];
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

function nearest(clientX: number): number {
  const box = wrap.value!.getBoundingClientRect();
  const { t0, t1 } = geo.value;
  const t = t0 + ((clientX - box.left - PAD) / Math.max(1, box.width - PAD * 2)) * (t1 - t0);
  let best = 0;
  props.points.forEach((p, i) => {
    if (Math.abs(p[0] - t) < Math.abs(props.points[best]![0] - t)) best = i;
  });
  return best;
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
  <div ref="wrap" class="spark-wrap">
    <p v-if="points.length < 2" class="empty-spark">No data in the last 24 h</p>
    <svg
      v-else
      class="spark"
      :viewBox="`0 0 ${geo.w} ${geo.h + 6}`"
      :width="geo.w"
      :height="geo.h + 6"
      tabindex="0"
      role="img"
      :aria-label="summary"
      @pointermove="show(nearest($event.clientX), $event.clientX)"
      @pointerleave="clear"
      @focus="show(points.length - 1)"
      @blur="clear"
      @keydown="onKey"
    >
      <path class="area" :d="geo.area" />
      <line class="base" :x1="PAD" :x2="geo.w - PAD" :y1="geo.h - 1.5" :y2="geo.h - 1.5" />
      <path class="line" :d="geo.line" />
      <rect
        v-for="t in outages"
        :key="t"
        class="outage"
        :x="geo.x(t) - geo.step / 2"
        :y="geo.h + 1"
        :width="geo.step"
        height="4"
        rx="1"
      />
      <line v-if="active !== null && marker" class="cross" :x1="marker.cx" :x2="marker.cx" y1="2" :y2="geo.h" />
      <circle v-if="marker" class="dot" :cx="marker.cx" :cy="marker.cy" r="4" />
    </svg>
  </div>
</template>

<style scoped>
.spark-wrap { width: 100%; min-width: 0; }
.spark { display: block; overflow: visible; touch-action: pan-y; cursor: crosshair; }
.area { fill: var(--accent-wash); }
.line { fill: none; stroke: var(--accent); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.base { stroke: var(--axis); stroke-width: 1; }
.dot { fill: var(--accent); stroke: var(--surface); stroke-width: 2; }
.outage { fill: var(--critical); }
.cross { stroke: var(--ink-2); stroke-width: 1; }
.empty-spark { margin: 0; height: 40px; display: grid; align-items: center; color: var(--ink-2); font-size: 0.75rem; }
</style>
