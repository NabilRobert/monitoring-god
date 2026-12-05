<script setup lang="ts">
import type { Tone } from "../../model/status";

// A status is a shape, a color and a word together, never color alone:
// a circle for good, a triangle for warning, a diamond for critical.
// `plain`: the label in medium weight, for a list of many.
defineProps<{ tone: Tone; label?: string; plain?: boolean }>();

const MARK: Record<Tone, string> = {
  good: "size-2.5 rounded-full bg-good",
  warning: "h-2.5 w-2.75 bg-warning [clip-path:polygon(50%_0,100%_100%,0_100%)]",
  critical: "size-2.25 rotate-45 rounded-[2px] bg-critical",
  muted: "size-2.5 rounded-full bg-axis",
};
</script>

<template>
  <span class="inline-flex items-center gap-1.5 text-13 whitespace-nowrap"
    :class="[plain ? 'font-medium' : 'font-semibold', { 'text-ink-2': tone === 'muted' }]">
    <span class="flex-none forced-colors:forced-color-adjust-none" :class="MARK[tone]" aria-hidden="true" />{{ label }}
  </span>
</template>
