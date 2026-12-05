<script setup lang="ts">
import { AppWindow, Bell, Globe, LayoutDashboard, Server } from "@lucide/vue";
import { onMounted, onUnmounted, ref, watch } from "vue";

// The sections, as icons: a rail on the left on wide screens, a tab bar at
// the bottom on phones. The one in view is marked as the current one.
// `ready`: the sections are on the page (they render with the first state).
const props = defineProps<{ ready: boolean }>();

const sections = [
  { id: "now", label: "Now", icon: LayoutDashboard },
  { id: "apps", label: "Apps", icon: AppWindow },
  { id: "traffic", label: "Traffic", icon: Globe },
  { id: "server", label: "Server", icon: Server },
  { id: "feed", label: "Feed", icon: Bell },
];

const current = ref("now");
let observer: IntersectionObserver | undefined;

function observeSections(): void {
  for (const s of sections) {
    const el = document.getElementById(s.id);
    if (el) observer?.observe(el);
  }
}

onMounted(() => {
  // A section is current while it crosses a band a little above the middle.
  observer = new IntersectionObserver(
    (entries) => {
      const seen = entries.find((e) => e.isIntersecting);
      if (seen) current.value = seen.target.id;
    },
    { rootMargin: "-35% 0px -60% 0px" },
  );
  observeSections();
});
watch(() => props.ready, observeSections, { flush: "post" });
onUnmounted(() => observer?.disconnect());
</script>

<template>
  <nav class="rail" aria-label="Sections">
    <a class="logo" href="#now" aria-label="Fern, top of the page">
      <img src="/icon.svg" alt="" width="28" height="28" />
    </a>
    <ul>
      <li v-for="s in sections" :key="s.id">
        <a :href="`#${s.id}`" :aria-current="current === s.id ? 'location' : undefined" :title="s.label">
          <component :is="s.icon" :size="20" :stroke-width="1.75" aria-hidden="true" />
          <span class="label">{{ s.label }}</span>
        </a>
      </li>
    </ul>
  </nav>
</template>

<style scoped>
.rail {
  position: fixed; z-index: 20; left: 0; right: 0; bottom: 0;
  background: color-mix(in srgb, var(--chrome) 92%, transparent); backdrop-filter: blur(14px);
  border-top: 1px solid var(--edge); padding-bottom: env(safe-area-inset-bottom);
}
.logo { display: none; }
ul { display: flex; justify-content: space-around; }
li { flex: 1; }
a {
  display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 8px 4px 6px;
  color: var(--ink-3); text-decoration: none; font-size: 0.6875rem; font-weight: 600;
  transition: color 0.15s;
}
a:hover { color: var(--ink); }
a[aria-current] { color: var(--accent-strong); }

@media (min-width: 1024px) {
  .rail {
    top: 0; right: auto; width: 76px; padding: 18px 0; border-top: 0; border-right: 1px solid var(--edge);
    display: flex; flex-direction: column; align-items: center; gap: 28px; background: var(--chrome);
  }
  .logo { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 14px; background: var(--accent-wash); padding: 0; }
  ul { flex-direction: column; gap: 6px; }
  a { width: 48px; height: 48px; padding: 0; justify-content: center; border-radius: 14px; position: relative; }
  a:hover { background: var(--surface-2); }
  a[aria-current] { background: var(--accent-wash); }
  a[aria-current]::before {
    content: ""; position: absolute; left: -14px; top: 12px; bottom: 12px; width: 3px; border-radius: 0 3px 3px 0; background: var(--accent);
  }
  .label {
    position: absolute; left: 58px; padding: 4px 8px; border-radius: 8px; white-space: nowrap;
    background: var(--surface-3); color: var(--ink); font-size: 0.75rem; opacity: 0; pointer-events: none; transition: opacity 0.12s;
  }
  a:hover .label, a:focus-visible .label { opacity: 1; }
}
@media (forced-colors: active) { a[aria-current] { outline: 2px solid CanvasText; } }
</style>
