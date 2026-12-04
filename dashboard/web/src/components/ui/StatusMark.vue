<script setup lang="ts">
// A status is a shape, a color and a word together, never color alone:
// a circle for good, a triangle for warning, a diamond for critical.
export type Tone = "good" | "warning" | "critical" | "muted";
defineProps<{ tone: Tone; label?: string }>();
</script>

<template>
  <span class="status" :class="tone"><span class="mark" aria-hidden="true" />{{ label }}</span>
</template>

<style scoped>
.status { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; font-size: 0.8125rem; white-space: nowrap; }
.mark { width: 10px; height: 10px; flex: none; border-radius: 50%; background: var(--axis); }
.good .mark { background: var(--good); }
.warning .mark { background: var(--warning); border-radius: 0; clip-path: polygon(50% 0, 100% 100%, 0 100%); width: 11px; }
.critical .mark { background: var(--critical); border-radius: 2px; transform: rotate(45deg); width: 9px; height: 9px; }
.muted { color: var(--ink-2); }
@media (forced-colors: active) { .mark { forced-color-adjust: none; } }
</style>
