<script setup lang="ts">
import { computed } from "vue";
import { level, type Level } from "../../format";

// The fill carries severity; the track is a lighter step of the same ramp.
const props = withDefaults(defineProps<{ ratio: number; label: string; tone?: Level; warn?: number; crit?: number }>(), {
  tone: undefined,
  warn: 0.8,
  crit: 0.95,
});
const clamped = computed(() => Math.max(0, Math.min(1, props.ratio)));
const severity = computed(() => props.tone ?? level(props.ratio, props.warn, props.crit));
</script>

<template>
  <div
    class="meter"
    :class="severity"
    role="meter"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.round(clamped * 100)"
    :aria-label="label"
  >
    <i :style="{ width: `${(clamped * 100).toFixed(1)}%` }" />
  </div>
</template>

<style scoped>
.meter { position: relative; height: 8px; border-radius: 999px; background: var(--track); overflow: hidden; }
i { position: absolute; inset: 0 auto 0 0; border-radius: 999px; background: var(--accent); }
.warning i { background: var(--warning); }
.critical i { background: var(--critical); }
@media (forced-colors: active) { i { forced-color-adjust: none; } }
</style>
