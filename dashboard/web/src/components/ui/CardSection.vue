<script setup lang="ts">
import type { Component } from "vue";

// A dashboard card: a title with an optional icon chip, a hint, and room on
// the right of the header for a control (the `actions` slot).
defineProps<{ title: string; hint?: string; titleId?: string; icon?: Component }>();
</script>

<template>
  <section class="flex min-w-0 flex-col gap-3.5 rounded-card border border-edge bg-surface p-4 shadow-card sm:px-5 sm:pt-4.5 sm:pb-5" :aria-labelledby="titleId">
    <header class="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
      <div class="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1">
        <span v-if="icon" class="grid size-7.5 flex-none place-items-center rounded-[10px] bg-accent-wash text-accent-strong" aria-hidden="true">
          <component :is="icon" :size="16" :stroke-width="1.75" />
        </span>
        <h2 :id="titleId" class="text-16">{{ title }}</h2>
        <span v-if="hint" class="hint">{{ hint }}</span>
      </div>
      <slot name="actions" />
    </header>
    <slot />
  </section>
</template>
