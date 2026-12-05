<script setup lang="ts">
import { Workflow } from "@lucide/vue";
import type { PipelineCheck } from "../types";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

defineProps<{ checks: PipelineCheck[] }>();
</script>

<template>
  <CardSection title="Monitoring" :icon="Workflow" hint="the stack itself">
    <ul class="flex flex-col gap-2">
      <li v-for="c in checks" :key="c.name" class="grid gap-x-2.5">
        <StatusMark :tone="c.ok ? 'good' : 'critical'" :label="c.name" />
        <small class="pl-4 text-12 text-ink-2">{{ c.ok ? c.detail : `not working: ${c.detail}` }}</small>
      </li>
    </ul>
  </CardSection>
</template>
