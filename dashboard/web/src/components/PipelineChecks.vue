<script setup lang="ts">
import { Workflow } from "@lucide/vue";
import type { PipelineCheck } from "../types";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

defineProps<{ checks: PipelineCheck[] }>();
</script>

<template>
  <CardSection title="Monitoring" :icon="Workflow" hint="the stack itself">
    <ul class="checks">
      <li v-for="c in checks" :key="c.name" class="check">
        <StatusMark :tone="c.ok ? 'good' : 'critical'" :label="c.name" />
        <small>{{ c.ok ? c.detail : `not working: ${c.detail}` }}</small>
      </li>
    </ul>
  </CardSection>
</template>

<style scoped>
.checks { display: flex; flex-direction: column; gap: 8px; }
.check { display: grid; gap: 0 10px; }
small { color: var(--ink-2); font-size: 0.75rem; padding-left: 16px; }
</style>
