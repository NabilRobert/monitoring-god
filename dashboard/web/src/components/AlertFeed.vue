<script setup lang="ts">
import { Bell } from "@lucide/vue";
import { computed } from "vue";
import { useFeed } from "../composables/useFeed";
import FeedChart from "./FeedChart.vue";
import FeedFilters from "./FeedFilters.vue";
import FeedMessage from "./FeedMessage.vue";
import CardSection from "./ui/CardSection.vue";

// A copy of every message Alertmanager sent to Telegram (dashboard/feed.py).
const { filters, items, chart, next, failed, loadOlder } = useFeed();

const emptyText = computed(() =>
  filters.q || filters.kind
    ? "No messages match these filters."
    : "No messages in this range. Each Telegram message lands here too, once Alertmanager's webhook to the dashboard is on.",
);
</script>

<template>
  <CardSection title="Alerts feed" :icon="Bell" title-id="feed-title" hint="each message sent to Telegram" class="feed">
    <FeedFilters v-model="filters" />
    <FeedChart v-if="chart" :page="chart" />
    <p v-if="failed && !items.length" class="error-banner">Couldn't load the feed: retrying.</p>
    <p v-else-if="!items.length" class="empty">{{ emptyText }}</p>
    <ol v-else class="messages">
      <FeedMessage v-for="m in items" :key="m.id" :message="m" />
    </ol>
    <button v-if="next !== null" class="more" type="button" @click="loadOlder">Load older messages</button>
  </CardSection>
</template>

<style scoped>
.messages { display: flex; flex-direction: column; gap: 8px; }
.more { font: inherit; font-size: 0.875rem; font-weight: 600; color: var(--link); background: var(--surface-2); border: 0; border-radius: 10px; padding: 10px; cursor: pointer; }
/* Beside the dashboard (App.vue), the panel fills the screen's height and
   the messages scroll inside it. */
@media (min-width: 1320px) {
  .feed { max-height: calc(100vh - 110px); overflow: hidden; }
  .messages { overflow-y: auto; min-height: 0; flex: 1; padding-right: 4px; }
}
</style>
