<script setup lang="ts">
import { computed } from "vue";
import { level, type Level } from "../../format";

// The fill carries severity; the track is a lighter step of the same ramp.
// `thin`: 6px, to sit inside a pill.
const props = withDefaults(defineProps<{ ratio: number; label: string; tone?: Level; warn?: number; crit?: number; thin?: boolean }>(), {
  tone: undefined,
  thin: false,
  warn: 0.8,
  crit: 0.95,
});
const clamped = computed(() => Math.max(0, Math.min(1, props.ratio)));
const severity = computed(() => props.tone ?? level(props.ratio, props.warn, props.crit));

const FILL: Record<Level, string> = { "": "bg-accent", warning: "bg-warning", critical: "bg-critical" };
</script>

<template>
  <div
    class="relative overflow-hidden rounded-full bg-track"
    :class="thin ? 'h-1.5' : 'h-2'"
    role="meter"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.round(clamped * 100)"
    :aria-label="label"
  >
    <i
      class="absolute inset-y-0 left-0 rounded-full forced-colors:forced-color-adjust-none"
      :class="FILL[severity]"
      :style="{ width: `${(clamped * 100).toFixed(1)}%` }"
    />
  </div>
</template>
