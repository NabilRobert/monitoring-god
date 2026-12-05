<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { clock, day, plural } from "../../format";
import type { Point } from "../../types";

// One series of counts, one bar per step (an hour or a day), the last bar
// ending now. Accent color: a single series needs no legend, the caption
// names it. The current step's bar is the bright one, the rest are muted.
// Each bar has a tooltip by pointer or keyboard.
const props = withDefaults(
  defineProps<{ bars: Point[]; stepS: number; unit: string; height?: number }>(),
  { height: 48 },
);

const hourly = computed(() => props.stepS === 3600);
const peak = computed(() => Math.max(1, ...props.bars.map((b) => b[1])));

/** "Dec 4 13:00–14:00" for an hour, "24 h to Dec 4 13:42" for a day. */
function span(end: number): string {
  const endMs = end * 1000;
  const startMs = endMs - props.stepS * 1000;
  return hourly.value ? `${day(startMs)} ${clock(startMs)}–${clock(endMs)} WIB` : `24 h to ${day(endMs)} ${clock(endMs)} WIB`;
}

function tip(b: Point, el: HTMLElement): void {
  const r = el.getBoundingClientRect();
  showTooltip(r.left + r.width / 2, r.bottom - props.height, plural(b[1], props.unit), [{ text: span(b[0]) }]);
}

const first = computed(() => {
  const b = props.bars[0];
  if (!b) return "";
  const startMs = (b[0] - props.stepS) * 1000;
  return hourly.value ? clock(startMs) : day(startMs);
});
</script>

<template>
  <div class="bars-wrap">
    <div class="bars" :style="{ height: `${height + 2}px` }">
      <div
        v-for="b in bars"
        :key="b[0]"
        class="slot"
        :tabindex="b[1] ? 0 : -1"
        :aria-label="`${span(b[0])}: ${plural(b[1], unit)}`"
        @pointerenter="tip(b, $event.currentTarget as HTMLElement)"
        @focus="tip(b, $event.currentTarget as HTMLElement)"
        @pointerleave="hideTooltip"
        @blur="hideTooltip"
      >
        <i v-if="b[1]" :style="{ height: `${Math.max(2, (b[1] / peak) * height)}px` }" />
      </div>
    </div>
    <div class="axis">
      <span>{{ first }}</span>
      <span>now</span>
    </div>
  </div>
</template>

<style scoped>
.bars-wrap { min-width: 0; }
.bars { display: flex; align-items: flex-end; gap: 2px; border-bottom: 1px solid var(--axis); }
.slot { flex: 1 1 0; height: 100%; display: flex; align-items: flex-end; justify-content: center; min-width: 0; }
.slot i { display: block; width: 100%; max-width: 18px; background: color-mix(in oklab, var(--accent) 50%, transparent); border-radius: 4px 4px 0 0; transition: background 0.12s; }
.slot:last-child i, .slot:hover i, .slot:focus-visible i { background: var(--accent-strong); }
.slot:focus-visible { outline-offset: 0; }
.axis { display: flex; justify-content: space-between; font-size: 0.6875rem; color: var(--ink-2); margin-top: 4px; }
@media (forced-colors: active) { .slot i { forced-color-adjust: none; } }
</style>
