<script setup lang="ts">
import { nextTick, ref, watch } from "vue";
import { tooltip } from "../../composables/useTooltip";

const box = ref<HTMLElement | null>(null);
const pos = ref({ left: 0, top: 0 });

// Placed above the pointer, kept inside the window.
watch(
  () => [tooltip.visible, tooltip.x, tooltip.y, tooltip.value],
  async () => {
    if (!tooltip.visible) return;
    await nextTick();
    const r = box.value?.getBoundingClientRect();
    if (!r) return;
    const left = Math.max(8, Math.min(tooltip.x - r.width / 2, window.innerWidth - r.width - 8));
    const above = tooltip.y - r.height - 12;
    pos.value = { left, top: above < 8 ? tooltip.y + 16 : above };
  },
);
</script>

<template>
  <div v-show="tooltip.visible" ref="box" class="tooltip" role="tooltip" :style="{ left: `${pos.left}px`, top: `${pos.top}px` }">
    <b>{{ tooltip.value }}</b>
    <span v-for="(row, i) in tooltip.rows" :key="i" class="row">
      <i v-if="row.color" class="key" :style="{ background: row.color }" />{{ row.text }}
    </span>
  </div>
</template>

<style scoped>
.tooltip {
  position: fixed; z-index: 50; pointer-events: none; max-width: 240px;
  background: var(--ink); color: var(--surface); border-radius: 8px; padding: 6px 9px;
  font-size: 0.75rem; line-height: 1.35; box-shadow: 0 6px 20px rgba(0, 0, 0, 0.2);
  display: flex; flex-direction: column;
}
b { font-size: 0.875rem; font-weight: 650; font-variant-numeric: tabular-nums; }
.row { display: flex; align-items: center; gap: 6px; font-variant-numeric: tabular-nums; }
.key { width: 10px; height: 2px; border-radius: 1px; display: inline-block; }
</style>
