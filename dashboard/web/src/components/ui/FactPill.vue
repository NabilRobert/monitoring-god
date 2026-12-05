<script setup lang="ts">
import type { PillTone } from "../../format";

// A label and a value in a pill. --pill-bg lets a parent on a tinted panel
// keep it visible.
withDefaults(defineProps<{ label: string; value: string; tone?: PillTone }>(), { tone: "" });

const TONES: Record<PillTone, string> = {
  "": "bg-[color:var(--pill-bg,var(--color-surface-2))] text-ink-2",
  warn: "bg-warning-wash text-warning-ink",
  bad: "bg-critical-wash text-critical-ink",
};
</script>

<template>
  <span class="inline-flex items-center gap-1.5 rounded-full px-2.25 py-0.75 text-12 whitespace-nowrap" :class="TONES[tone]">
    {{ label }} <b class="font-semibold" :class="{ 'text-ink': !tone }">{{ value }}</b><slot />
  </span>
</template>
