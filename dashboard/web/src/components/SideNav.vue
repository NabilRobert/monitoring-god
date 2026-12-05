<script setup lang="ts">
import { AppWindow, Bell, Globe, LayoutDashboard, MessageCircle, Server } from "@lucide/vue";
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
  { id: "chat", label: "Chat", icon: MessageCircle },
  { id: "feed", label: "Feed", icon: Bell },
];

const current = ref("now");
// The current section: accent text, and on the rail a wash with a bar at the edge.
const here =
  "text-accent-strong lg:bg-accent-wash forced-colors:outline-2 forced-colors:outline-[CanvasText] " +
  "lg:before:absolute lg:before:top-3 lg:before:bottom-3 lg:before:-left-3.5 lg:before:w-0.75 lg:before:rounded-r-[3px] lg:before:bg-accent lg:before:content-['']";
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
  <nav
    class="fixed inset-x-0 bottom-0 z-20 border-t border-edge bg-chrome/92 pb-[env(safe-area-inset-bottom)] backdrop-blur-[14px] lg:top-0 lg:right-auto lg:flex lg:w-19 lg:flex-col lg:items-center lg:gap-7 lg:border-t-0 lg:border-r lg:bg-chrome lg:py-4.5"
    aria-label="Sections"
  >
    <a class="hidden size-11 place-items-center rounded-[14px] bg-accent-wash lg:grid" href="#now" aria-label="Fern, top of the page">
      <img src="/icon.svg" alt="" width="28" height="28" />
    </a>
    <ul class="flex justify-around lg:flex-col lg:gap-1.5">
      <li v-for="s in sections" :key="s.id" class="flex-1">
        <a
          :href="`#${s.id}`"
          class="group flex flex-col items-center gap-0.5 px-1 pt-2 pb-1.5 text-11 font-semibold no-underline transition-colors duration-150 lg:relative lg:size-12 lg:justify-center lg:rounded-[14px] lg:p-0"
          :class="current === s.id ? here : 'text-ink-3 hover:text-ink lg:hover:bg-surface-2'"
          :aria-current="current === s.id ? 'location' : undefined"
          :title="s.label"
        >
          <component :is="s.icon" :size="20" :stroke-width="1.75" aria-hidden="true" />
          <span
            class="lg:pointer-events-none lg:absolute lg:left-14.5 lg:rounded-lg lg:bg-surface-3 lg:px-2 lg:py-1 lg:text-12 lg:whitespace-nowrap lg:text-ink lg:opacity-0 lg:transition-opacity lg:duration-120 lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100"
          >{{ s.label }}</span>
        </a>
      </li>
    </ul>
  </nav>
</template>
