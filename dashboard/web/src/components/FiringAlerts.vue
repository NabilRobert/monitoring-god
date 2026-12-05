<script setup lang="ts">
import { Siren } from "@lucide/vue";
import { computed } from "vue";
import type { State } from "../types";
import AlertItem from "./AlertItem.vue";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ state: State }>();

const hint = computed(() => {
  const all = props.state.firing.length;
  const live = props.state.firing.filter((a) => !a.muted).length;
  return all ? `${live} live${all > live ? `, ${all - live} muted` : ""}` : "";
});
</script>

<template>
  <CardSection title="Firing now" :icon="Siren" :hint="hint">
    <p v-if="state.errors.alerts" class="error-banner">
      Couldn't read Alertmanager ({{ state.errors.alerts }}). Telegram is the source of truth until it's back.
    </p>
    <p v-else-if="!state.firing.length" class="calm">
      <StatusMark tone="good" label="Nothing firing" /> Telegram would tell you too, the moment anything starts.
    </p>
    <ul v-else class="list">
      <AlertItem v-for="a in state.firing" :key="a.fingerprint" :alert="a" :kind="a.labels.severity === 'page' ? 'page' : 'ticket'" />
    </ul>

    <template v-if="state.notes.length">
      <h3>Seen here only <span class="hint">no alert covers these</span></h3>
      <ul class="list">
        <li v-for="n in state.notes" :key="n" class="note">{{ n }}</li>
      </ul>
    </template>

    <template v-if="state.events.length">
      <h3>Recent events <span class="hint">last 5 minutes</span></h3>
      <ul class="list">
        <AlertItem v-for="a in state.events" :key="a.fingerprint" :alert="a" kind="event" />
      </ul>
    </template>
  </CardSection>
</template>

<style scoped>
.list { display: flex; flex-direction: column; gap: 8px; }
.calm { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; color: var(--ink-2); font-size: 0.875rem; margin: 0; }
h3 { font-size: 0.875rem; margin-top: 6px; display: flex; gap: 8px; align-items: baseline; }
.note { font-size: 0.875rem; padding: 8px 12px; border-radius: 10px; background: var(--warning-wash); color: var(--warning-ink); }
</style>
