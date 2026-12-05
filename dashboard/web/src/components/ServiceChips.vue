<script setup lang="ts">
import { Cog } from "@lucide/vue";
import { computed } from "vue";
import type { Unit } from "../types";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ units: Unit[]; failed: string[] }>();

// The watched units, plus any other unit systemd reports as failed.
const chips = computed(() => {
  const watched = new Set(props.units.map((u) => u.unit));
  return [...props.units, ...props.failed.filter((u) => !watched.has(u)).map((unit) => ({ unit, active: "failed" }))];
});
const tone = (active: string) => (active === "active" ? "good" : active === "failed" ? "critical" : "warning");
</script>

<template>
  <CardSection title="Services" :icon="Cog" hint="systemd">
    <p v-if="!chips.length" class="empty">No report from the host collector yet.</p>
    <ul v-else class="chips">
      <li v-for="u in chips" :key="u.unit" class="chip">
        <StatusMark :tone="tone(u.active)" :label="u.active === 'active' ? u.unit : `${u.unit} · ${u.active}`" />
      </li>
    </ul>
  </CardSection>
</template>

<style scoped>
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { background: var(--surface-2); border-radius: 999px; padding: 4px 10px 4px 8px; }
.chip :deep(.status) { font-weight: 500; }
</style>
