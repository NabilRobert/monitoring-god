<script setup lang="ts">
import { BellOff, LogOut, Moon, RefreshCw, Sun, SunMoon, TriangleAlert } from "@lucide/vue";
import { computed } from "vue";
import { useTheme } from "../composables/useTheme";
import { alertCounts } from "../model/status";
import type { Overall, State } from "../types";

// `title`: the page on screen (composables/usePage.ts).
const props = defineProps<{ state: State | null; updated: string; loading: boolean; title: string }>();
defineEmits<{ refresh: [] }>();

const { theme, cycle } = useTheme();
const themeIcon = computed(() => ({ dark: Moon, light: Sun, auto: SunMoon })[theme.value]);
const themeLabel = computed(() => `Theme: ${theme.value === "auto" ? "automatic" : theme.value}. Change`);
const counts = computed(() => (props.state ? alertCounts(props.state) : null));

const DOT: Record<Overall, string> = {
  ok: "bg-good shadow-[0_0_0_3px_var(--color-good-wash)]",
  warning: "bg-warning shadow-[0_0_0_3px_var(--color-warning-wash)]",
  critical: "bg-critical shadow-[0_0_0_3px_var(--color-critical-wash)]",
};
// A count that isn't zero takes its color (muted stays plain); zero stays quiet.
const COUNTS = [
  { key: "paging", word: "paging", icon: TriangleAlert, size: 18, on: "bg-critical-wash text-critical" },
  { key: "look", word: "to look at", icon: TriangleAlert, size: 18, on: "bg-warning-wash text-warning" },
  { key: "muted", word: "muted", icon: BellOff, size: 17, on: "" },
] as const;
const quiet = "bg-surface text-ink-3 min-[860px]:bg-transparent";

const count = "inline-flex flex-1 items-center justify-center gap-1.5 rounded-[10px] px-2.5 py-1.25 text-13 min-[860px]:flex-none";
const iconButton = "grid size-9 cursor-pointer place-items-center rounded-[10px] text-ink-2 hover:bg-surface-2 hover:text-ink";
// On a phone the counts keep their words for screen readers only.
const word = "max-[459px]:sr-only";
</script>

<template>
  <header
    class="sticky top-0 z-10 flex flex-wrap items-center gap-x-4 gap-y-2.5 border-b border-edge bg-chrome/88 px-3.5 pt-[calc(10px+env(safe-area-inset-top))] pb-2.5 backdrop-blur-[14px] min-[860px]:flex-nowrap min-[860px]:px-6 min-[860px]:py-3.5"
  >
    <div class="mr-auto flex min-w-0 items-center gap-2.5">
      <h1 class="text-18 min-[860px]:text-21">{{ title }}</h1>
      <span v-if="state" class="inline-flex items-center gap-1.75 rounded-full bg-surface-2 px-2.5 py-1 text-13 font-[550] whitespace-nowrap text-ink-2">
        <span class="size-2 rounded-full" :class="DOT[state.overall]" aria-hidden="true" />{{ state.host_label }}
      </span>
    </div>

    <ul v-if="counts" class="order-3 flex w-full gap-1 min-[860px]:order-none min-[860px]:w-auto min-[860px]:gap-1.5" aria-label="Alerts now">
      <li
        v-for="c in COUNTS"
        :key="c.key"
        :class="[count, (counts[c.key] && c.on) || quiet]"
        :title="`${counts[c.key]} ${c.word}`"
      >
        <component :is="c.icon" :size="c.size" aria-hidden="true" />
        <b class="text-15 tabular-nums" :class="counts[c.key] ? 'text-ink' : 'text-ink-2'">{{ counts[c.key] }}</b>
        <span :class="[word, { 'text-ink': counts[c.key] }]">{{ c.word }}</span>
      </li>
    </ul>

    <div class="flex items-center gap-0.5">
      <span class="mr-1.5 text-12 whitespace-nowrap text-ink-3 max-[459px]:hidden">{{ updated }}</span>
      <button :class="iconButton" type="button" aria-label="Refresh now" title="Refresh now" @click="$emit('refresh')">
        <RefreshCw :size="17" :class="{ 'animate-spin': loading }" aria-hidden="true" />
      </button>
      <button :class="iconButton" type="button" :aria-label="themeLabel" :title="themeLabel" @click="cycle">
        <component :is="themeIcon" :size="17" aria-hidden="true" />
      </button>
      <form method="post" action="/_gate/logout">
        <button :class="iconButton" type="submit" aria-label="Sign out" title="Sign out"><LogOut :size="17" aria-hidden="true" /></button>
      </form>
    </div>
  </header>
</template>
