<script setup lang="ts">
// A label and a value in a pill. --pill-bg lets a parent on a tinted panel
// keep it visible.
defineProps<{ label: string; value: string; tone?: "" | "warn" | "bad" }>();
</script>

<template>
  <span class="fact" :class="tone">{{ label }} <b>{{ value }}</b><slot /></span>
</template>

<style scoped>
.fact {
  font-size: 0.75rem; background: var(--pill-bg, var(--surface-2)); border-radius: 999px; padding: 3px 9px;
  color: var(--ink-2); white-space: nowrap; display: inline-flex; align-items: center; gap: 6px;
}
b { color: var(--ink); font-weight: 600; }
.warn { background: var(--warning-wash); color: var(--warning-ink); }
.bad { background: var(--critical-wash); color: var(--critical-ink); }
.warn b, .bad b { color: inherit; }
</style>
