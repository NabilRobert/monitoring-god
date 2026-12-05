<script setup lang="ts">
import { MousePointerClick } from "@lucide/vue";
import { computed } from "vue";
import { clock, wib } from "../format";
import { BLOCK_CLASS, spanClass } from "../model/chat";
import type { ChatLine } from "../types";

// One line of the chat: Arthur's on the right, Fern's on the left, laid out
// from blocks of spans (model/chat.ts). Her buttons show as labels only:
// the page reads the chat, it doesn't tap.
const props = defineProps<{ line: ChatLine }>();

const mine = computed(() => props.line.type !== "fern");
const sentAt = computed(() => props.line.at * 1000);
</script>

<template>
  <li class="flex max-w-[88%] flex-col gap-1" :class="mine ? 'self-end items-end' : 'self-start items-start'">
    <p
      v-if="line.type === 'tap'"
      class="flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-13 text-ink-2"
    >
      <MousePointerClick :size="14" :stroke-width="1.75" aria-hidden="true" />
      <span>Tapped <b class="font-semibold text-ink">{{ line.text }}</b></span>
    </p>
    <p
      v-else-if="line.type === 'arthur'"
      class="rounded-2xl rounded-br-md bg-accent-wash px-3 py-2 text-14 whitespace-pre-wrap wrap-anywhere"
    >{{ line.text }}</p>
    <div
      v-else
      class="grid gap-1.5 rounded-2xl rounded-bl-md bg-surface-2 px-3 py-2 text-14"
      :class="{ 'opacity-60': line.deleted }"
    >
      <div v-for="(block, i) in line.blocks" :key="i" :class="BLOCK_CLASS[block.kind]">
        <template v-for="(s, j) in block.spans" :key="j">
          <a v-if="s.href" :href="s.href" target="_blank" rel="noopener noreferrer" :class="spanClass(s)">{{ s.t }}</a>
          <span v-else :class="spanClass(s)">{{ s.t }}</span>
        </template>
      </div>
      <div v-if="line.buttons?.length" class="mt-0.5 grid gap-1">
        <div v-for="(row, r) in line.buttons" :key="r" class="flex gap-1">
          <span
            v-for="(label, c) in row"
            :key="c"
            class="flex-1 truncate rounded-lg bg-surface-3 px-2 py-1 text-center text-13 font-semibold text-link"
          >{{ label }}</span>
        </div>
      </div>
    </div>
    <time class="px-1 text-11 text-ink-3" :datetime="new Date(sentAt).toISOString()" :title="`${wib(sentAt)} WIB`">
      {{ clock(sentAt) }}<template v-if="line.edited"> · edited</template><template v-if="line.deleted"> · deleted in Telegram</template>
    </time>
  </li>
</template>
