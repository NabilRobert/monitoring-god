<script setup lang="ts">
import { Container as ContainerIcon } from "@lucide/vue";
import { computed } from "vue";
import { bytes } from "../format";
import { containersHint, groupContainers } from "../model/containers";
import type { Container } from "../types";
import ContainerRow from "./ContainerRow.vue";
import CardSection from "./ui/CardSection.vue";

const props = defineProps<{ containers: Container[] }>();

const groups = computed(() => groupContainers(props.containers));
const hint = computed(() => containersHint(props.containers, groups.value));
</script>

<template>
  <CardSection title="Containers" :icon="ContainerIcon" :hint="hint">
    <p v-if="!containers.length" class="empty">No containers reported yet: is the host collector's cron job installed?</p>
    <ul v-else class="flex flex-col gap-4">
      <li v-for="g in groups" :key="g.name">
        <div class="mb-2 flex items-baseline justify-between gap-2 border-b border-line pb-1 text-13 text-ink-2">
          <b class="text-14 font-[650] text-ink">{{ g.name }}</b>
          <span class="tabular-nums">{{ g.items.length }} · {{ bytes(g.memory) }}</span>
        </div>
        <ul class="flex flex-col gap-2.5">
          <ContainerRow v-for="c in g.items" :key="c.id" :container="c" />
        </ul>
      </li>
    </ul>
  </CardSection>
</template>
