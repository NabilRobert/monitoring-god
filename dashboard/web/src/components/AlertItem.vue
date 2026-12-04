<script setup lang="ts">
import { computed } from "vue";
import { safeUrl, spaced, wibIso } from "../format";
import type { Alert } from "../types";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ alert: Alert; kind: "page" | "ticket" | "event" }>();

const TONES = { page: "critical", ticket: "warning", event: "muted" } as const;
const WORDS = { page: "Page", ticket: "Ticket", event: "Event" } as const;

const meta = computed(() => {
  const l = props.alert.labels;
  const when = `${props.kind === "event" ? "at" : "since"} ${wibIso(props.alert.startsAt)}`;
  return [l.app, l.user && `user ${l.user}`, l.source && `from ${l.source}`, when].filter(Boolean).join(" · ");
});
const runbook = computed(() => safeUrl(props.alert.runbook));
</script>

<template>
  <li class="alert" :class="[kind, { muted: alert.muted }]">
    <div class="head">
      <StatusMark :tone="TONES[kind]" :label="WORDS[kind]" />
      <span class="name">{{ spaced(alert.labels.alertname ?? "Alert") }}</span>
      <span class="meta">{{ meta }}</span>
      <span v-if="alert.muted" class="meta">(silenced or inhibited)</span>
    </div>
    <p v-if="alert.summary" class="summary">{{ alert.summary }}</p>
    <a v-if="runbook" class="link" :href="runbook" target="_blank" rel="noopener noreferrer">Runbook</a>
  </li>
</template>

<style scoped>
.alert { border-radius: 10px; padding: 10px 12px; background: var(--surface-2); border-left: 4px solid var(--axis); display: grid; gap: 2px; }
.page { border-left-color: var(--critical); }
.ticket { border-left-color: var(--warning); }
.event { border-left-color: var(--accent); }
.muted { opacity: 0.7; }
.head { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.name { font-weight: 650; }
.meta { color: var(--ink-2); font-size: 0.8125rem; }
.summary { margin: 0; overflow-wrap: anywhere; }
.link { font-size: 0.8125rem; justify-self: start; }
</style>
