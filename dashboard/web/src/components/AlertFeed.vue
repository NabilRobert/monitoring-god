<script setup lang="ts">
import { Bell } from "@lucide/vue";
import { computed } from "vue";
import { useFeed } from "../composables/useFeed";
import { feedEmptyText } from "../model/feed";
import FeedChart from "./FeedChart.vue";
import FeedFilters from "./FeedFilters.vue";
import FeedMessage from "./FeedMessage.vue";
import CardSection from "./ui/CardSection.vue";

// A copy of every message Alertmanager sent to Telegram (dashboard/feed.py),
// on a page of its own.
const { filters, items, chart, next, failed, loadOlder } = useFeed();
const emptyText = computed(() => feedEmptyText(filters));
</script>

<template>
  <CardSection title="Alerts feed" :icon="Bell" title-id="feed-title" hint="each message sent to Telegram">
    <FeedFilters v-model="filters" />
    <FeedChart v-if="chart" :page="chart" />
    <p v-if="failed && !items.length" class="error-banner">Couldn't load the feed: retrying.</p>
    <p v-else-if="!items.length" class="empty">{{ emptyText }}</p>
    <ol v-else class="flex flex-col gap-2">
      <FeedMessage v-for="m in items" :key="m.id" :message="m" />
    </ol>
    <button
      v-if="next !== null"
      class="cursor-pointer rounded-[10px] bg-surface-2 p-2.5 text-14 font-semibold text-link"
      type="button"
      @click="loadOlder"
    >Load older messages</button>
  </CardSection>
</template>
