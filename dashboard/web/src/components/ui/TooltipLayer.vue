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
  <div
    v-show="tooltip.visible"
    ref="box"
    class="pointer-events-none fixed z-50 flex max-w-60 flex-col rounded-lg bg-ink px-2.25 py-1.5 text-12 leading-[1.35] text-surface shadow-[0_6px_20px_rgba(0,0,0,0.2)]"
    role="tooltip"
    :style="{ left: `${pos.left}px`, top: `${pos.top}px` }"
  >
    <b class="text-14 font-[650] tabular-nums">{{ tooltip.value }}</b>
    <span v-for="(row, i) in tooltip.rows" :key="i" class="flex items-center gap-1.5 tabular-nums">
      <i v-if="row.color" class="inline-block h-0.5 w-2.5 rounded-[1px]" :style="{ background: row.color }" />{{ row.text }}
    </span>
  </div>
</template>
