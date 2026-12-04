<script setup lang="ts">
import { computed } from "vue";
import { hideTooltip, showTooltip, type TipRow } from "../composables/useTooltip";
import { clock, day, plural } from "../format";
import type { FeedPage } from "../types";

// Messages per hour (24 h) or per day, stacked by kind. The kinds are
// states (page, ticket, resolved), so they wear the status colors, and the
// legend names them: color never carries them alone.
const props = defineProps<{ page: FeedPage }>();

const KINDS = [
  { key: "page", label: "Page", color: "var(--critical)" },
  { key: "ticket", label: "Ticket", color: "var(--warning)" },
  { key: "resolved", label: "Resolved", color: "var(--good)" },
] as const;
const HEIGHT = 80;

const chart = computed(() => {
  const p = props.page;
  const n = p.n_buckets ?? 0;
  const size = p.bucket_s ?? 86400;
  const since = p.since ?? 0;
  const byIndex = new Map((p.buckets ?? []).map((b) => [b.bucket, b]));
  const hourly = size === 3600;
  const columns = Array.from({ length: n }, (_, i) => {
    const b = byIndex.get(i) ?? { page: 0, ticket: 0, resolved: 0 };
    const start = (since + i * size) * 1000;
    return { start, counts: b, total: b.page + b.ticket + b.resolved, label: hourly ? clock(start) : day(start) };
  });
  const peak = Math.max(1, ...columns.map((c) => c.total));
  const total = columns.reduce((s, c) => s + c.total, 0);
  const paged = columns.reduce((s, c) => s + c.counts.page, 0);
  return { columns, peak, total, paged, hourly, size, n };
});

const title = computed(() => (chart.value.hourly ? "Messages per hour, last 24 h" : `Messages per day, last ${chart.value.n} days`));

type Column = (typeof chart.value.columns)[number];

function segHeight(v: number): number {
  return Math.max(2, (v / chart.value.peak) * HEIGHT);
}

function describe(c: Column): string {
  return `${c.label}: ${plural(c.total, "message")}, ${c.counts.page} paged, ${c.counts.ticket} tickets, ${c.counts.resolved} resolved`;
}

function tip(c: Column, el: HTMLElement): void {
  const r = el.getBoundingClientRect();
  const when = chart.value.hourly ? `${day(c.start)} ${c.label}–${clock(c.start + 3_600_000)} WIB` : `${c.label} (WIB)`;
  const rows: TipRow[] = [{ text: when }];
  for (const k of KINDS) if (c.counts[k.key]) rows.push({ text: `${c.counts[k.key]} ${k.label.toLowerCase()}`, color: k.color });
  showTooltip(r.left + r.width / 2, r.bottom - HEIGHT, plural(c.total, "message"), rows);
}
</script>

<template>
  <figure class="chart">
    <figcaption>
      <span>{{ title }}</span>
      <span class="hint">{{ plural(chart.total, "message") }}<template v-if="chart.paged"> · {{ chart.paged }} paged</template></span>
    </figcaption>
    <div class="columns" :style="{ height: `${HEIGHT + 4}px` }">
      <div
        v-for="c in chart.columns"
        :key="c.start"
        class="col"
        :tabindex="c.total ? 0 : -1"
        :aria-label="describe(c)"
        @pointerenter="tip(c, $event.currentTarget as HTMLElement)"
        @focus="tip(c, $event.currentTarget as HTMLElement)"
        @pointerleave="hideTooltip"
        @blur="hideTooltip"
      >
        <div class="stack">
          <template v-for="k in KINDS" :key="k.key">
            <i v-if="c.counts[k.key]" :class="k.key" :style="{ height: `${segHeight(c.counts[k.key])}px` }" />
          </template>
        </div>
      </div>
    </div>
    <div class="axis">
      <span>{{ chart.columns[0]?.label }}</span>
      <span>{{ chart.hourly ? "now" : "today" }}</span>
    </div>
    <ul class="legend" aria-label="Legend">
      <li v-for="k in KINDS" :key="k.key"><span class="swatch" :class="k.key" />{{ k.label }}</li>
    </ul>
  </figure>
</template>

<style scoped>
.chart { margin: 0; }
figcaption { display: flex; justify-content: space-between; gap: 8px; font-size: 0.8125rem; color: var(--ink-2); margin-bottom: 6px; }
.columns { display: flex; align-items: flex-end; gap: 2px; border-bottom: 1px solid var(--axis); }
.col { flex: 1 1 0; height: 100%; display: flex; align-items: flex-end; justify-content: center; min-width: 0; }
.stack { width: 100%; max-width: 24px; display: flex; flex-direction: column-reverse; gap: 2px; }
.stack i { display: block; width: 100%; }
.stack i:last-child { border-radius: 4px 4px 0 0; }
.col:hover .stack, .col:focus-visible .stack { filter: brightness(1.12); }
.col:focus-visible { outline-offset: 0; }
.page { background: var(--critical); }
.ticket { background: var(--warning); }
.resolved { background: var(--good); }
.axis { display: flex; justify-content: space-between; font-size: 0.6875rem; color: var(--ink-2); margin-top: 4px; }
.legend { display: flex; gap: 14px; margin-top: 8px; font-size: 0.75rem; color: var(--ink-2); }
.legend li { display: inline-flex; align-items: center; gap: 6px; }
.swatch { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
@media (forced-colors: active) { .stack i, .swatch { forced-color-adjust: none; } }
</style>
