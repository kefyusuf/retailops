<script setup lang="ts">
import type { RunSummary } from "../api/client";
import { formatTime } from "../lib/run";
import StatusPill from "./StatusPill.vue";

defineProps<{ runs: RunSummary[]; label: string }>();
</script>

<template>
  <div
    class="table-scroll"
    tabindex="0"
    role="region"
    :aria-label="label"
  >
    <table>
      <thead>
        <tr>
          <th scope="col">
            Request
          </th>
          <th scope="col">
            Status
          </th>
          <th
            scope="col"
            class="wide-only"
          >
            Started
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="run in runs"
          :key="run.run_id"
        >
          <td>
            <RouterLink
              class="row-link"
              :to="{ name: 'runs', query: { run: run.run_id } }"
            >
              {{ run.request_text }}
            </RouterLink>
          </td>
          <td><StatusPill :status="run.status" /></td>
          <td class="muted nowrap wide-only">
            {{ formatTime(run.created_at) }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
