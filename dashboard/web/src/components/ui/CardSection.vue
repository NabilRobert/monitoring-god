<script setup lang="ts">
import type { Component } from "vue";

// A dashboard card: a title with an optional icon chip, a hint, and room on
// the right of the header for a control (the `actions` slot).
defineProps<{ title: string; hint?: string; titleId?: string; icon?: Component }>();
</script>

<template>
  <section class="card" :aria-labelledby="titleId">
    <header class="head">
      <div class="title">
        <span v-if="icon" class="chip" aria-hidden="true"><component :is="icon" :size="16" :stroke-width="1.75" /></span>
        <h2 :id="titleId">{{ title }}</h2>
        <span v-if="hint" class="hint">{{ hint }}</span>
      </div>
      <slot name="actions" />
    </header>
    <slot />
  </section>
</template>

<style scoped>
.card {
  background: var(--surface); border: 1px solid var(--edge); border-radius: var(--radius); box-shadow: var(--shadow);
  padding: 16px; min-width: 0; display: flex; flex-direction: column; gap: 14px;
}
.head { display: flex; align-items: center; justify-content: space-between; gap: 8px 12px; flex-wrap: wrap; }
.title { display: flex; align-items: center; gap: 4px 10px; flex-wrap: wrap; min-width: 0; }
.chip { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 10px; background: var(--accent-wash); color: var(--accent-strong); flex: none; }
h2 { font-size: 1rem; }
@media (min-width: 720px) { .card { padding: 18px 20px 20px; } }
</style>
