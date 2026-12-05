<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip } from "../../composables/useTooltip";
import { plural } from "../../format";
import { barSpan, barStart } from "../../model/charts";
import type { Point } from "../../types";

// One series of counts, one bar per step (an hour or a day), the last bar
// ending now. Accent color: a single series needs no legend, the caption
// names it. The current step's bar is the bright one, the rest are muted.
// Each bar has a tooltip by pointer or keyboard.
const props = withDefaults(
  defineProps<{ bars: Point[]; stepS: number; unit: string; height?: number }>(),
  { height: 48 },
);

const peak = computed(() => Math.max(1, ...props.bars.map((b) => b[1])));
const first = computed(() => barStart(props.bars, props.stepS));

function tip(b: Point, el: HTMLElement): void {
  const r = el.getBoundingClientRect();
  showTooltip(r.left + r.width / 2, r.bottom - props.height, plural(b[1], props.unit), [{ text: barSpan(b[0], props.stepS) }]);
}
</script>

<template>
  <div class="min-w-0">
    <div class="flex items-end gap-0.5 border-b border-axis" :style="{ height: `${height + 2}px` }">
      <div
        v-for="b in bars"
        :key="b[0]"
        class="group flex h-full min-w-0 flex-1 items-end justify-center focus-visible:outline-offset-0"
        :tabindex="b[1] ? 0 : -1"
        :aria-label="`${barSpan(b[0], stepS)}: ${plural(b[1], unit)}`"
        @pointerenter="tip(b, $event.currentTarget as HTMLElement)"
        @focus="tip(b, $event.currentTarget as HTMLElement)"
        @pointerleave="hideTooltip"
        @blur="hideTooltip"
      >
        <i
          v-if="b[1]"
          class="block w-full max-w-[18px] rounded-t-sm bg-accent/50 transition-colors group-last:bg-accent-strong group-hover:bg-accent-strong group-focus-visible:bg-accent-strong forced-colors:forced-color-adjust-none"
          :style="{ height: `${Math.max(2, (b[1] / peak) * height)}px` }"
        />
      </div>
    </div>
    <div class="mt-1 flex justify-between text-11 text-ink-2">
      <span>{{ first }}</span>
      <span>now</span>
    </div>
  </div>
</template>
