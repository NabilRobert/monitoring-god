<script setup lang="ts">
import { Cog } from "@lucide/vue";
import { computed } from "vue";
import { serviceChips, unitLabel, unitTone } from "../model/host";
import type { Unit } from "../types";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ units: Unit[]; failed: string[] }>();
const chips = computed(() => serviceChips(props.units, props.failed));
</script>

<template>
  <CardSection title="Services" :icon="Cog" hint="systemd">
    <p v-if="!chips.length" class="empty">No report from the host collector yet.</p>
    <ul v-else class="flex flex-wrap gap-1.5">
      <li v-for="u in chips" :key="u.unit" class="rounded-full bg-surface-2 py-1 pr-2.5 pl-2">
        <StatusMark :tone="unitTone(u.active)" :label="unitLabel(u)" plain />
      </li>
    </ul>
  </CardSection>
</template>
