<script setup lang="ts">
import { computed } from "vue";
import { safeUrl, spaced, wib, wibIso } from "../format";
import type { FeedMessage } from "../types";

// One Telegram message, laid out like deploy/alertmanager/templates/telegram.tmpl:
// headline, context line, one bullet per alert, the runbook.
const props = defineProps<{ message: FeedMessage }>();

const kind = computed(() => {
  if (props.message.status === "resolved") return "resolved";
  return props.message.commonLabels.severity === "page" ? "page" : "ticket";
});
const labels = computed(() => props.message.commonLabels);
const context = computed(() => {
  const l = labels.value;
  const n = props.message.alerts.length;
  return [l.host, l.app, l.user && `user ${l.user}`, n > 1 && `${n} alerts`].filter(Boolean).join(" · ");
});
const firing = computed(() => props.message.alerts.filter((a) => a.status === "firing"));
const resolved = computed(() => props.message.alerts.filter((a) => a.status === "resolved"));
const runbook = computed(() => safeUrl(props.message.alerts[0]?.annotations.runbook_url));
const sortedLabels = computed(() => Object.entries(labels.value).sort(([a], [b]) => a.localeCompare(b)));
const sentAt = computed(() => props.message.received_at * 1000);
</script>

<template>
  <li class="msg" :class="kind">
    <div class="head">
      <span class="badge" :class="kind">{{ kind.toUpperCase() }}</span>
      <span class="title">{{ spaced(labels.alertname ?? "Alert") }}</span>
      <time :datetime="new Date(sentAt).toISOString()" title="Sent to Telegram (WIB)">{{ wib(sentAt) }}</time>
    </div>
    <p v-if="context" class="context">{{ context }}</p>
    <ul class="alerts">
      <li v-for="(a, i) in firing" :key="`f${i}`">
        {{ a.annotations.summary || spaced(a.labels.alertname ?? "") }}
        <small>{{ a.labels.event_id ? "at" : "since" }} {{ wibIso(a.startsAt) }}</small>
      </li>
      <li v-for="(a, i) in resolved" :key="`r${i}`" class="ok">
        {{ a.annotations.summary || spaced(a.labels.alertname ?? "") }}
        <small>{{ wibIso(a.startsAt) }} → {{ wibIso(a.endsAt) }}</small>
      </li>
    </ul>
    <small v-if="message.truncated" class="hint">and {{ message.truncated }} more alerts</small>
    <div class="foot">
      <a v-if="runbook" :href="runbook" target="_blank" rel="noopener noreferrer">Runbook</a>
      <details>
        <summary>Labels</summary>
        <dl>
          <template v-for="[k, v] in sortedLabels" :key="k">
            <dt>{{ k }}</dt>
            <dd>{{ v }}</dd>
          </template>
        </dl>
      </details>
    </div>
  </li>
</template>

<style scoped>
.msg { background: var(--surface-2); border-radius: 12px; padding: 10px 12px; display: grid; gap: 4px; border-left: 4px solid var(--axis); }
.msg.page { border-left-color: var(--critical); }
.msg.ticket { border-left-color: var(--warning); }
.msg.resolved { border-left-color: var(--good); }
.head { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
time { margin-left: auto; color: var(--ink-2); font-size: 0.75rem; white-space: nowrap; }
.badge { font-size: 0.6875rem; font-weight: 700; letter-spacing: 0.04em; padding: 2px 7px; border-radius: 6px; }
.badge.page { background: var(--critical-wash); color: var(--critical-ink); }
.badge.ticket { background: var(--warning-wash); color: var(--warning-ink); }
.badge.resolved { background: var(--good-wash); color: var(--good-ink); }
.title { font-weight: 650; }
.context { margin: 0; color: var(--ink-2); font-size: 0.8125rem; font-style: italic; }
.alerts { margin-top: 2px; display: grid; gap: 4px; }
.alerts li { font-size: 0.875rem; overflow-wrap: anywhere; padding-left: 14px; position: relative; }
.alerts li::before { content: "•"; position: absolute; left: 2px; color: var(--ink-2); }
.alerts li.ok::before { content: "✓"; }
.alerts small { display: block; color: var(--ink-2); font-size: 0.75rem; }
.foot { display: flex; gap: 14px; font-size: 0.8125rem; align-items: baseline; }
details { font-size: 0.75rem; color: var(--ink-2); }
summary { cursor: pointer; }
dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 2px 10px; margin: 6px 0 0; }
dd { margin: 0; color: var(--ink); overflow-wrap: anywhere; font-family: ui-monospace, Menlo, Consolas, monospace; }
</style>
