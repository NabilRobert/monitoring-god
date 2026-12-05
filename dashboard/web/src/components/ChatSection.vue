<script setup lang="ts">
import { MessageCircle } from "@lucide/vue";
import { nextTick, onMounted, ref, watch } from "vue";
import { useChat } from "../composables/useChat";
import { clock, wib } from "../format";
import { dayBreak } from "../model/chat";
import ChatBubble from "./ChatBubble.vue";
import FeedMessage from "./FeedMessage.vue";
import CardSection from "./ui/CardSection.vue";

// The Telegram chat as the gate saw it (ADR-017): what Arthur typed and
// tapped, Fern's answers, the alerts, and her own events, newest at the
// bottom. Telegram gives a bot no history, so it starts when the copy did.
const { items, showAlerts, older, loaded, failed, loadOlder } = useChat();

const list = ref<HTMLElement | null>(null);
// Follow new lines only when already at the bottom: reading back stays put.
let follow = true;

function atBottom(): boolean {
  const el = list.value;
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < 40;
}

watch(
  () => items.value.length,
  async () => {
    const el = list.value;
    if (!el || !follow) return;
    await nextTick();
    el.scrollTop = el.scrollHeight;
  },
  { flush: "post" },
);

async function older_(): Promise<void> {
  const el = list.value;
  const fromBottom = el ? el.scrollHeight - el.scrollTop : 0;
  await loadOlder();
  await nextTick();
  // Keep the line that was on top where it was.
  if (el) el.scrollTop = el.scrollHeight - fromBottom;
}

onMounted(() => list.value?.addEventListener("scroll", () => (follow = atBottom()), { passive: true }));
</script>

<template>
  <CardSection title="Chat with Fern" :icon="MessageCircle" title-id="chat-title" hint="the Telegram chat, as the gate sees it">
    <template #actions>
      <label class="flex cursor-pointer items-center gap-2 text-13 text-ink-2">
        <input v-model="showAlerts" type="checkbox" class="size-4 accent-accent" />
        Alerts
      </label>
    </template>

    <p v-if="failed && !loaded" class="error-banner">Can't load the chat. Retrying every few seconds.</p>
    <p v-else-if="loaded && !items.length" class="empty">
      Nothing yet. The copy starts with the gate: send Fern /status in Telegram and it shows here.
    </p>
    <div v-show="items.length" ref="list" class="flex h-[calc(100dvh-20rem)] min-h-72 flex-col gap-2.5 overflow-y-auto pr-1 sm:h-[calc(100dvh-17rem)] lg:h-[calc(100dvh-13rem)]">
      <button
        v-if="older !== null"
        class="cursor-pointer self-center rounded-[10px] bg-surface-2 px-3 py-1.5 text-13 font-semibold text-link"
        type="button"
        @click="older_"
      >Load older</button>
      <ol class="flex flex-col gap-2.5" aria-live="polite" aria-relevant="additions">
        <template v-for="(item, i) in items" :key="item.key">
          <li v-if="dayBreak(items, i)" class="self-center rounded-full bg-surface-2 px-2.5 py-0.5 text-12 text-ink-2" aria-hidden="true">
            {{ dayBreak(items, i) }}
          </li>
          <FeedMessage v-if="item.type === 'alert'" :message="item.alert" class="max-w-[88%] self-start" />
          <li
            v-else-if="item.type === 'note'"
            class="max-w-[92%] self-center text-center text-12 wrap-anywhere"
            :class="item.level === 'warning' ? 'rounded-lg bg-warning-wash px-2.5 py-1 text-warning-ink' : 'text-ink-3'"
          ><time class="tabular-nums opacity-80" :datetime="new Date(item.at * 1000).toISOString()" :title="wib(item.at * 1000)">{{ clock(item.at * 1000) }}</time> · {{ item.text }}</li>
          <ChatBubble v-else :line="item" />
        </template>
      </ol>
    </div>
  </CardSection>
</template>
