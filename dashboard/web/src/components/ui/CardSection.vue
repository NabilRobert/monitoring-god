<script setup lang="ts">
defineProps<{ title: string; hint?: string; titleId?: string }>();
</script>

<template>
  <section class="card" :aria-labelledby="titleId">
    <header class="head">
      <h2 :id="titleId">{{ title }}</h2>
      <span v-if="hint" class="hint">{{ hint }}</span>
    </header>
    <slot />
  </section>
</template>

<style scoped>
.card {
  background: var(--surface); border-radius: var(--radius); box-shadow: var(--shadow);
  padding: 14px 16px 16px; min-width: 0; display: flex; flex-direction: column; gap: 12px;
}
.head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
h2 { font-size: 1rem; }
@media (min-width: 720px) { .card { padding: 16px 20px 20px; } }
</style>
