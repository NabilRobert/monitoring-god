<script setup lang="ts">
import { AppWindow, Bell, Globe, LayoutDashboard, MessageCircle, Server } from "@lucide/vue";
import type { Component } from "vue";
import { PAGES, type Page } from "../composables/usePage";

// The pages, as icons: a rail on the left on wide screens, a tab bar at
// the bottom on phones. The one on screen is marked as the current one.
defineProps<{ current: Page }>();

const ICONS: Record<Page, Component> = {
  now: LayoutDashboard,
  apps: AppWindow,
  traffic: Globe,
  server: Server,
  chat: MessageCircle,
  feed: Bell,
};

// The current page: accent text, and on the rail a wash with a bar at the edge.
const here =
  "text-accent-strong lg:bg-accent-wash forced-colors:outline-2 forced-colors:outline-[CanvasText] " +
  "lg:before:absolute lg:before:top-3 lg:before:bottom-3 lg:before:-left-3.5 lg:before:w-0.75 lg:before:rounded-r-[3px] lg:before:bg-accent lg:before:content-['']";
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-20 border-t border-edge bg-chrome/92 pb-[env(safe-area-inset-bottom)] backdrop-blur-[14px] lg:top-0 lg:right-auto lg:flex lg:w-19 lg:flex-col lg:items-center lg:gap-7 lg:border-t-0 lg:border-r lg:bg-chrome lg:py-4.5"
    aria-label="Pages"
  >
    <a class="hidden size-11 place-items-center rounded-[14px] bg-accent-wash lg:grid" href="#now" aria-label="Fern, the Now page">
      <img src="/icon.svg" alt="" width="28" height="28" />
    </a>
    <ul class="flex justify-around lg:flex-col lg:gap-1.5">
      <li v-for="p in PAGES" :key="p.id" class="flex-1">
        <a
          :href="`#${p.id}`"
          class="group flex flex-col items-center gap-0.5 px-1 pt-2 pb-1.5 text-11 font-semibold no-underline transition-colors duration-150 lg:relative lg:size-12 lg:justify-center lg:rounded-[14px] lg:p-0"
          :class="current === p.id ? here : 'text-ink-3 hover:text-ink lg:hover:bg-surface-2'"
          :aria-current="current === p.id ? 'page' : undefined"
          :title="p.label"
        >
          <component :is="ICONS[p.id]" :size="20" :stroke-width="1.75" aria-hidden="true" />
          <span
            class="lg:pointer-events-none lg:absolute lg:left-14.5 lg:rounded-lg lg:bg-surface-3 lg:px-2 lg:py-1 lg:text-12 lg:whitespace-nowrap lg:text-ink lg:opacity-0 lg:transition-opacity lg:duration-120 lg:group-hover:opacity-100 lg:group-focus-visible:opacity-100"
          >{{ p.label }}</span>
        </a>
      </li>
    </ul>
  </nav>
</template>
