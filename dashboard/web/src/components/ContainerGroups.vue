<script setup lang="ts">
import { Container as ContainerIcon } from "@lucide/vue";
import { computed } from "vue";
import { bytes, plural } from "../format";
import type { Container } from "../types";
import ContainerRow from "./ContainerRow.vue";
import CardSection from "./ui/CardSection.vue";

// Whatever runs, grouped by compose project: nothing to list by hand.
// Groups with a problem come first, then the heaviest.
const props = defineProps<{ containers: Container[] }>();

const memory = (cs: Container[]) => cs.reduce((sum, c) => sum + (c.memory ?? 0), 0);

const groups = computed(() => {
  const byProject = new Map<string, Container[]>();
  for (const c of props.containers) {
    const key = c.project || "no project";
    byProject.set(key, [...(byProject.get(key) ?? []), c]);
  }
  return [...byProject.entries()]
    .map(([name, items]) => ({ name, items, memory: memory(items), problem: items.some((c) => c.attention) }))
    .sort((a, b) => Number(b.problem) - Number(a.problem) || b.memory - a.memory);
});

const hint = computed(() => `${plural(props.containers.length, "container")} in ${plural(groups.value.length, "project")}`);
</script>

<template>
  <CardSection title="Containers" :icon="ContainerIcon" :hint="hint">
    <p v-if="!containers.length" class="empty">No containers reported yet: is the host collector's cron job installed?</p>
    <ul v-else class="groups">
      <li v-for="g in groups" :key="g.name">
        <div class="group-head">
          <b>{{ g.name }}</b>
          <span class="num">{{ g.items.length }} · {{ bytes(g.memory) }}</span>
        </div>
        <ul class="rows">
          <ContainerRow v-for="c in g.items" :key="c.id" :container="c" />
        </ul>
      </li>
    </ul>
  </CardSection>
</template>

<style scoped>
.groups { display: flex; flex-direction: column; gap: 16px; }
.group-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 0.8125rem; color: var(--ink-2); margin-bottom: 8px; padding-bottom: 4px; border-bottom: 1px solid var(--line); }
.group-head b { color: var(--ink); font-weight: 650; font-size: 0.875rem; }
.rows { display: flex; flex-direction: column; gap: 10px; }
</style>
