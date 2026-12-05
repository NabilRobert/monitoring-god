<script setup lang="ts">
import { computed } from "vue";
import { safeUrl, spaced } from "../format";
import { alertMeta, type AlertKind } from "../model/status";
import type { Alert } from "../types";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ alert: Alert; kind: AlertKind }>();

const TONES = { page: "critical", ticket: "warning", event: "muted" } as const;
const WORDS = { page: "Page", ticket: "Ticket", event: "Event" } as const;
const EDGE = { page: "border-l-critical", ticket: "border-l-warning", event: "border-l-accent" } as const;

const meta = computed(() => alertMeta(props.alert, props.kind));
const runbook = computed(() => safeUrl(props.alert.runbook));
</script>

<template>
  <li class="grid gap-0.5 rounded-[10px] border-l-4 bg-surface-2 px-3 py-2.5" :class="[EDGE[kind], { 'opacity-70': alert.muted }]">
    <div class="flex flex-wrap items-baseline gap-2">
      <StatusMark :tone="TONES[kind]" :label="WORDS[kind]" />
      <span class="font-[650]">{{ spaced(alert.labels.alertname ?? "Alert") }}</span>
      <span class="text-13 text-ink-2">{{ meta }}</span>
      <span v-if="alert.muted" class="text-13 text-ink-2">(silenced or inhibited)</span>
    </div>
    <p v-if="alert.summary" class="wrap-anywhere">{{ alert.summary }}</p>
    <a v-if="runbook" class="justify-self-start text-13" :href="runbook" target="_blank" rel="noopener noreferrer">Runbook</a>
  </li>
</template>
