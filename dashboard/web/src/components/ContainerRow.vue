<script setup lang="ts">
import { computed } from "vue";
import { bytes } from "../format";
import { containerHealth, containerUsage, shortName } from "../model/containers";
import type { Container } from "../types";
import MeterBar from "./ui/MeterBar.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ container: Container }>();

const health = computed(() => containerHealth(props.container));
const usage = computed(() => containerUsage(props.container));
</script>

<!-- Phone: the name on its own line, the meter and figures under it.
     Wider: name, meter and figures side by side. A shared minimum for the
     figures keeps the meters aligned row to row. -->
<template>
  <li
    class="grid grid-cols-[minmax(0,1fr)_minmax(12.5rem,auto)] items-center gap-x-3 gap-y-1 [grid-template-areas:'name_name'_'meter_fig'] sm:grid-cols-[minmax(140px,1fr)_minmax(120px,1.3fr)_minmax(150px,auto)] sm:[grid-template-areas:'name_meter_fig']"
  >
    <div class="flex min-w-0 items-center gap-2 [grid-area:name]">
      <StatusMark :tone="health.tone" />
      <span class="truncate font-[550]" :title="container.image ? `${container.name} (${container.image})` : container.name">{{ shortName(container) }}</span>
      <span class="hint">{{ health.word }}</span>
    </div>
    <MeterBar
      v-if="container.memory_limit && container.memory != null"
      class="[grid-area:meter]"
      :ratio="container.memory / container.memory_limit"
      :warn="0.85"
      :label="`${container.name}: memory used of its cap`"
    />
    <span v-else class="[grid-area:meter]" />
    <span class="text-right text-13 whitespace-nowrap text-ink-2 tabular-nums [grid-area:fig]">
      <b class="font-semibold text-ink">{{ bytes(container.memory) }}</b> {{ usage }}
    </span>
  </li>
</template>
