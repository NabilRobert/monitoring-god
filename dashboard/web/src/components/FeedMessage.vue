<script setup lang="ts">
import { computed } from "vue";
import { safeUrl, spaced, wib, wibIso } from "../format";
import { messageContext, messageKind, type MessageKind, sortedLabels, splitAlerts } from "../model/feed";
import type { FeedMessage } from "../types";

// One Telegram message, laid out like deploy/alertmanager/templates/telegram.tmpl:
// headline, context line, one bullet per alert, the runbook.
const props = defineProps<{ message: FeedMessage }>();

const EDGE: Record<MessageKind, string> = { page: "border-l-critical", ticket: "border-l-warning", resolved: "border-l-good" };
const BADGE: Record<MessageKind, string> = {
  page: "bg-critical-wash text-critical-ink",
  ticket: "bg-warning-wash text-warning-ink",
  resolved: "bg-good-wash text-good-ink",
};

const kind = computed(() => messageKind(props.message));
const labels = computed(() => props.message.commonLabels);
const context = computed(() => messageContext(props.message));
const alerts = computed(() => splitAlerts(props.message));
const runbook = computed(() => safeUrl(props.message.alerts[0]?.annotations.runbook_url));
const sentAt = computed(() => props.message.received_at * 1000);

const bullet = "relative pl-3.5 text-14 wrap-anywhere before:absolute before:left-0.5 before:text-ink-2";
const when = "block text-12 text-ink-2";
</script>

<template>
  <li class="grid gap-1 rounded-xl border-l-4 bg-surface-2 px-3 py-2.5" :class="EDGE[kind]">
    <div class="flex flex-wrap items-baseline gap-2">
      <span class="rounded-md px-1.75 py-0.5 text-11 font-bold tracking-[0.04em]" :class="BADGE[kind]">{{ kind.toUpperCase() }}</span>
      <span class="font-[650]">{{ spaced(labels.alertname ?? "Alert") }}</span>
      <time class="ml-auto text-12 whitespace-nowrap text-ink-2" :datetime="new Date(sentAt).toISOString()" title="Sent to Telegram (WIB)">{{ wib(sentAt) }}</time>
    </div>
    <p v-if="context" class="text-13 text-ink-2 italic">{{ context }}</p>
    <ul class="mt-0.5 grid gap-1">
      <li v-for="(a, i) in alerts.firing" :key="`f${i}`" :class="[bullet, `before:content-['•']`]">
        {{ a.annotations.summary || spaced(a.labels.alertname ?? "") }}
        <small :class="when">{{ a.labels.event_id ? "at" : "since" }} {{ wibIso(a.startsAt) }}</small>
      </li>
      <li v-for="(a, i) in alerts.resolved" :key="`r${i}`" :class="[bullet, `before:content-['✓']`]">
        {{ a.annotations.summary || spaced(a.labels.alertname ?? "") }}
        <small :class="when">{{ wibIso(a.startsAt) }} → {{ wibIso(a.endsAt) }}</small>
      </li>
    </ul>
    <small v-if="message.truncated" class="hint">and {{ message.truncated }} more alerts</small>
    <div class="flex items-baseline gap-3.5 text-13">
      <a v-if="runbook" :href="runbook" target="_blank" rel="noopener noreferrer">Runbook</a>
      <details class="text-12 text-ink-2">
        <summary class="cursor-pointer">Labels</summary>
        <dl class="mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2.5 gap-y-0.5">
          <template v-for="[k, v] in sortedLabels(message)" :key="k">
            <dt>{{ k }}</dt>
            <dd class="font-mono text-ink wrap-anywhere">{{ v }}</dd>
          </template>
        </dl>
      </details>
    </div>
  </li>
</template>
