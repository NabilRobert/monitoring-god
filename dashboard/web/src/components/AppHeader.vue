<script setup lang="ts">
import { computed } from "vue";
import { useTheme } from "../composables/useTheme";

defineProps<{ hostLabel: string; updated: string; loading: boolean }>();
defineEmits<{ refresh: [] }>();

const { theme, cycle } = useTheme();
const themeLabel = computed(() => `Theme: ${{ auto: "automatic", light: "light", dark: "dark" }[theme.value]}`);
const sections = [
  { href: "#now", label: "Now" },
  { href: "#apps", label: "Apps" },
  { href: "#traffic", label: "Traffic" },
  { href: "#server", label: "Server" },
  { href: "#feed", label: "Alerts feed" },
];
</script>

<template>
  <header class="top">
    <div class="bar">
      <a class="brand" href="#now">
        <img src="/icon.svg" alt="" width="24" height="24" />
        <span class="name">{{ hostLabel }}</span>
        <span class="sub">monitor</span>
      </a>
      <div class="actions">
        <span class="updated">{{ updated }}</span>
        <button class="icon" :class="{ spin: loading }" type="button" aria-label="Refresh now" title="Refresh now" @click="$emit('refresh')">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v5h-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
        </button>
        <button class="icon" type="button" :aria-label="themeLabel" :title="themeLabel" @click="cycle">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2" /><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" /></svg>
        </button>
        <form method="post" action="/_gate/logout"><button class="text" type="submit">Sign out</button></form>
      </div>
    </div>
    <nav class="tabs" aria-label="Sections">
      <a v-for="s in sections" :key="s.href" :href="s.href">{{ s.label }}</a>
    </nav>
  </header>
</template>

<style scoped>
.top { position: sticky; top: 0; z-index: 10; background: var(--brand); color: var(--brand-ink); padding-top: env(safe-area-inset-top); }
.bar { max-width: 1440px; margin: 0 auto; padding: 10px 16px 6px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.brand { display: flex; align-items: center; gap: 8px; color: inherit; text-decoration: none; min-width: 0; }
.name { font-weight: 700; font-size: 1.0625rem; }
.sub { color: var(--brand-ink-2); }
.actions { display: flex; align-items: center; gap: 4px; }
form { margin: 0; }
.updated { color: var(--brand-ink-2); font-size: 0.8125rem; margin-right: 4px; white-space: nowrap; }
button { font: inherit; color: var(--brand-ink); background: transparent; border: 0; cursor: pointer; border-radius: 8px; min-height: 36px; }
button:hover { background: rgba(255, 255, 255, 0.12); }
.icon { width: 36px; display: grid; place-items: center; }
.text { padding: 0 10px; font-size: 0.875rem; }
.spin svg { animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.tabs { max-width: 1440px; margin: 0 auto; padding: 0 10px 8px; display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none; }
.tabs a { color: var(--brand-ink-2); text-decoration: none; font-size: 0.875rem; font-weight: 550; padding: 6px 12px; border-radius: 999px; white-space: nowrap; }
.tabs a:hover { color: var(--brand-ink); background: rgba(255, 255, 255, 0.1); }
@media (max-width: 420px) { .updated { display: none; } }
</style>
