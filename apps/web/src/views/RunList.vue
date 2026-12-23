<script setup lang="ts">
import { onMounted, ref } from "vue";

import { ApiError, listRuns, type RunSummary } from "../api/client";
import RunTable from "./RunTable.vue";

const runs = ref<RunSummary[] | null>(null);
const error = ref("");

onMounted(async () => {
  try {
    runs.value = (await listRuns()).items;
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load runs";
  }
});
</script>

<template>
  <h1>Your runs</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <section
    v-if="runs"
    class="card"
  >
    <RunTable
      v-if="runs.length"
      :runs="runs"
      label="Your runs"
    />
    <p v-else>
      You have not started any runs. <RouterLink to="/workspace">
        Start one in the Workspace
      </RouterLink>.
    </p>
  </section>
</template>
