<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import RunDetail from "./RunDetail.vue";
import RunList from "./RunList.vue";

const route = useRoute();
const runId = computed(() => (typeof route.query.run === "string" ? route.query.run : ""));
</script>

<template>
  <RunDetail
    v-if="runId"
    :key="runId"
    :run-id="runId"
  />
  <RunList v-else />
</template>
