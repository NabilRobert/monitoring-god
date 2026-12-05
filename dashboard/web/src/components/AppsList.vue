<script setup lang="ts">
import { AppWindow } from "@lucide/vue";
import type { AppProbe } from "../types";
import AppRow from "./AppRow.vue";
import CardSection from "./ui/CardSection.vue";

defineProps<{ apps: AppProbe[]; error?: string }>();
</script>

<template>
  <CardSection title="Apps" title-id="apps-title" :icon="AppWindow" hint="probed every 30 s · 24 h response time">
    <p v-if="error" class="error-banner">Couldn't read the probes ({{ error }}).</p>
    <p v-else-if="!apps.length" class="empty">No apps are probed yet: add them to deploy/targets/apps.yml.</p>
    <ul v-else>
      <AppRow v-for="a in apps" :key="a.instance" :app="a" />
    </ul>
  </CardSection>
</template>
