<script setup lang="ts">
import { AppWindow, Container, HardDrive, MemoryStick } from "@lucide/vue";
import { computed } from "vue";
import { asPercent, statTiles, type TileKey } from "../model/host";
import type { State } from "../types";
import SparkLine from "./ui/SparkLine.vue";

const props = defineProps<{ state: State }>();

const ICON: Record<TileKey, typeof AppWindow> = { apps: AppWindow, containers: Container, memory: MemoryStick, disk: HardDrive };
const tiles = computed(() => statTiles(props.state));
</script>

<template>
  <ul class="grid grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-3.5">
    <li v-for="t in tiles" :key="t.key" class="flex min-w-0 flex-col gap-0.5 rounded-card border border-edge bg-surface px-4 py-3.5 shadow-card sm:px-4.5 sm:py-4">
      <div class="mb-1.5 flex items-center justify-between gap-2">
        <span class="text-13 font-semibold text-ink-2">{{ t.label }}</span>
        <span class="grid size-7.5 flex-none place-items-center rounded-[10px] bg-surface-2 text-accent-strong" aria-hidden="true">
          <component :is="ICON[t.key]" :size="16" :stroke-width="1.75" />
        </span>
      </div>
      <span class="text-30 leading-[1.1] font-bold tracking-[-0.02em] tabular-nums">
        {{ t.value }}<small v-if="t.unit" class="text-15 font-[550] tracking-normal text-ink-3"> {{ t.unit }}</small>
      </span>
      <span class="min-h-[1.1em] truncate text-12 text-ink-2">{{ t.sub }}</span>
      <SparkLine v-if="t.trend" class="mt-2" :points="t.trend" :label="t.label" :format="asPercent" :max="1" :height="30" />
    </li>
  </ul>
</template>
