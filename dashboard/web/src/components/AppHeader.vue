<script setup lang="ts">
import { BellOff, LogOut, Moon, RefreshCw, Sun, SunMoon, TriangleAlert } from "@lucide/vue";
import { computed } from "vue";
import { useTheme } from "../composables/useTheme";
import type { State } from "../types";

const props = defineProps<{ state: State | null; updated: string; loading: boolean }>();
defineEmits<{ refresh: [] }>();

const { theme, cycle } = useTheme();
const themeIcon = computed(() => ({ dark: Moon, light: Sun, auto: SunMoon })[theme.value]);
const themeLabel = computed(() => `Theme: ${theme.value === "auto" ? "automatic" : theme.value}. Change`);

// What needs a look, counted the way Telegram sorts it: paging, then the
// rest (tickets and what only the dashboard sees), then muted.
const counts = computed(() => {
  const s = props.state;
  if (!s) return null;
  const live = s.firing.filter((a) => !a.muted);
  const paging = live.filter((a) => a.labels.severity === "page").length;
  return { paging, look: live.length - paging + s.notes.length, muted: s.firing.length - live.length };
});
</script>

<template>
  <header class="top">
    <div class="title">
      <h1>Overview</h1>
      <span v-if="state" class="host" :class="state.overall">
        <span class="dot" aria-hidden="true" />{{ state.host_label }}
      </span>
    </div>

    <ul v-if="counts" class="counts" aria-label="Alerts now">
      <li :class="{ on: counts.paging }" class="paging" :title="`${counts.paging} paging`">
        <TriangleAlert :size="18" aria-hidden="true" /><b>{{ counts.paging }}</b><span>paging</span>
      </li>
      <li :class="{ on: counts.look }" class="look" :title="`${counts.look} to look at`">
        <TriangleAlert :size="18" aria-hidden="true" /><b>{{ counts.look }}</b><span>to look at</span>
      </li>
      <li :class="{ on: counts.muted }" class="muted" :title="`${counts.muted} muted`">
        <BellOff :size="17" aria-hidden="true" /><b>{{ counts.muted }}</b><span>muted</span>
      </li>
    </ul>

    <div class="actions">
      <span class="updated">{{ updated }}</span>
      <button class="icon" :class="{ spin: loading }" type="button" aria-label="Refresh now" title="Refresh now" @click="$emit('refresh')">
        <RefreshCw :size="17" aria-hidden="true" />
      </button>
      <button class="icon" type="button" :aria-label="themeLabel" :title="themeLabel" @click="cycle">
        <component :is="themeIcon" :size="17" aria-hidden="true" />
      </button>
      <form method="post" action="/_gate/logout">
        <button class="icon" type="submit" aria-label="Sign out" title="Sign out"><LogOut :size="17" aria-hidden="true" /></button>
      </form>
    </div>
  </header>
</template>

<style scoped>
.top {
  position: sticky; top: 0; z-index: 10;
  display: flex; align-items: center; gap: 10px 16px; flex-wrap: wrap;
  padding: calc(10px + env(safe-area-inset-top)) 14px 10px;
  background: color-mix(in srgb, var(--chrome) 88%, transparent); backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--edge);
}
.title { display: flex; align-items: center; gap: 10px; min-width: 0; margin-right: auto; }
h1 { font-size: 1.125rem; }
.host {
  display: inline-flex; align-items: center; gap: 7px; padding: 4px 10px; border-radius: 999px;
  background: var(--surface-2); color: var(--ink-2); font-size: 0.8125rem; font-weight: 550; white-space: nowrap;
}
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--good); box-shadow: 0 0 0 3px var(--good-wash); }
.warning .dot { background: var(--warning); box-shadow: 0 0 0 3px var(--warning-wash); }
.critical .dot { background: var(--critical); box-shadow: 0 0 0 3px var(--critical-wash); }

.counts { display: flex; gap: 4px; order: 3; width: 100%; }
.counts li {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 10px;
  color: var(--ink-3); font-size: 0.8125rem; flex: 1; justify-content: center; background: var(--surface);
}
.counts b { font-size: 0.9375rem; font-variant-numeric: tabular-nums; color: var(--ink-2); }
.counts .on b { color: var(--ink); }
.paging.on { color: var(--critical); background: var(--critical-wash); }
.look.on { color: var(--warning); background: var(--warning-wash); }
.counts .on span { color: var(--ink); }

.actions { display: flex; align-items: center; gap: 2px; }
form { margin: 0; }
.updated { color: var(--ink-3); font-size: 0.75rem; margin-right: 6px; white-space: nowrap; }
.icon {
  width: 36px; height: 36px; display: grid; place-items: center; border-radius: 10px;
  color: var(--ink-2); background: transparent; border: 0; cursor: pointer;
}
.icon:hover { background: var(--surface-2); color: var(--ink); }
.spin :deep(svg) { animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* On a phone the counts keep their words for screen readers only. */
@media (max-width: 459px) {
  .updated { display: none; }
  .counts span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
}
@media (min-width: 860px) {
  .top { padding: 14px 24px; flex-wrap: nowrap; }
  h1 { font-size: 1.3125rem; }
  .counts { order: 0; width: auto; gap: 6px; }
  .counts li { flex: none; background: transparent; }
}
</style>
