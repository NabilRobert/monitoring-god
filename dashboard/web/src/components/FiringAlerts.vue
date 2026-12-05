<script setup lang="ts">
import { Siren } from "@lucide/vue";
import { computed } from "vue";
import { alertKind, firingHint } from "../model/status";
import type { State } from "../types";
import AlertItem from "./AlertItem.vue";
import CardSection from "./ui/CardSection.vue";
import StatusMark from "./ui/StatusMark.vue";

const props = defineProps<{ state: State }>();
const hint = computed(() => firingHint(props.state));

const subhead = "mt-1.5 flex items-baseline gap-2 text-14";
</script>

<template>
  <CardSection title="Firing now" :icon="Siren" :hint="hint">
    <p v-if="state.errors.alerts" class="error-banner">
      Couldn't read Alertmanager ({{ state.errors.alerts }}). Telegram is the source of truth until it's back.
    </p>
    <p v-else-if="!state.firing.length" class="flex flex-wrap items-center gap-2.5 text-14 text-ink-2">
      <StatusMark tone="good" label="Nothing firing" /> Telegram would tell you too, the moment anything starts.
    </p>
    <ul v-else class="flex flex-col gap-2">
      <AlertItem v-for="a in state.firing" :key="a.fingerprint" :alert="a" :kind="alertKind(a)" />
    </ul>

    <template v-if="state.notes.length">
      <h3 :class="subhead">Seen here only <span class="hint">no alert covers these</span></h3>
      <ul class="flex flex-col gap-2">
        <li v-for="n in state.notes" :key="n" class="rounded-[10px] bg-warning-wash px-3 py-2 text-14 text-warning-ink">{{ n }}</li>
      </ul>
    </template>

    <template v-if="state.events.length">
      <h3 :class="subhead">Recent events <span class="hint">last 5 minutes</span></h3>
      <ul class="flex flex-col gap-2">
        <AlertItem v-for="a in state.events" :key="a.fingerprint" :alert="a" kind="event" />
      </ul>
    </template>
  </CardSection>
</template>
