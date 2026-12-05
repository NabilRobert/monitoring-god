<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip, type TipRow } from "../composables/useTooltip";
import { plural } from "../format";
import { columnSpan, describeColumn, type FeedColumn, feedChart, feedChartTitle, MESSAGE_KINDS, type MessageKind } from "../model/feed";
import type { FeedPage } from "../types";

// Messages per hour (24 h) or per day, stacked by kind. The kinds are
// states (page, ticket, resolved), so they wear the status colors, and the
// legend names them: color never carries them alone.
const props = defineProps<{ page: FeedPage }>();

const HEIGHT = 80;
const FILL: Record<MessageKind, string> = { page: "bg-critical", ticket: "bg-warning", resolved: "bg-good" };
const TIP_COLOR: Record<MessageKind, string> = { page: "var(--color-critical)", ticket: "var(--color-warning)", resolved: "var(--color-good)" };

const chart = computed(() => feedChart(props.page));
const title = computed(() => feedChartTitle(chart.value));

const segHeight = (v: number): number => Math.max(2, (v / chart.value.peak) * HEIGHT);

function tip(c: FeedColumn, el: HTMLElement): void {
  const r = el.getBoundingClientRect();
  const rows: TipRow[] = [{ text: columnSpan(c, chart.value.hourly) }];
  for (const k of MESSAGE_KINDS) if (c.counts[k.key]) rows.push({ text: `${c.counts[k.key]} ${k.label.toLowerCase()}`, color: TIP_COLOR[k.key] });
  showTooltip(r.left + r.width / 2, r.bottom - HEIGHT, plural(c.total, "message"), rows);
}
</script>

<template>
  <figure class="m-0">
    <figcaption class="mb-1.5 flex justify-between gap-2 text-13 text-ink-2">
      <span>{{ title }}</span>
      <span class="hint">{{ plural(chart.total, "message") }}<template v-if="chart.paged"> · {{ chart.paged }} paged</template></span>
    </figcaption>
    <div class="flex items-end gap-0.5 border-b border-axis" :style="{ height: `${HEIGHT + 4}px` }">
      <div
        v-for="c in chart.columns"
        :key="c.start"
        class="group flex h-full min-w-0 flex-1 items-end justify-center focus-visible:outline-offset-0"
        :tabindex="c.total ? 0 : -1"
        :aria-label="describeColumn(c)"
        @pointerenter="tip(c, $event.currentTarget as HTMLElement)"
        @focus="tip(c, $event.currentTarget as HTMLElement)"
        @pointerleave="hideTooltip"
        @blur="hideTooltip"
      >
        <div class="flex w-full max-w-6 flex-col-reverse gap-0.5 group-hover:brightness-[1.12] group-focus-visible:brightness-[1.12]">
          <template v-for="k in MESSAGE_KINDS" :key="k.key">
            <i
              v-if="c.counts[k.key]"
              class="block w-full last:rounded-t-sm forced-colors:forced-color-adjust-none"
              :class="FILL[k.key]"
              :style="{ height: `${segHeight(c.counts[k.key])}px` }"
            />
          </template>
        </div>
      </div>
    </div>
    <div class="mt-1 flex justify-between text-11 text-ink-2">
      <span>{{ chart.columns[0]?.label }}</span>
      <span>{{ chart.hourly ? "now" : "today" }}</span>
    </div>
    <ul class="mt-2 flex gap-3.5 text-12 text-ink-2" aria-label="Legend">
      <li v-for="k in MESSAGE_KINDS" :key="k.key" class="inline-flex items-center gap-1.5">
        <span class="inline-block size-2.5 rounded-[2px] forced-colors:forced-color-adjust-none" :class="FILL[k.key]" />{{ k.label }}
      </li>
    </ul>
  </figure>
</template>
