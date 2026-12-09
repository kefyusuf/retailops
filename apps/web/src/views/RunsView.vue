<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";

import {
  ApiError,
  cancelRun,
  getRun,
  listRuns,
  type RunSummary,
} from "../api/client";
import { streamRunEvents, type SseEvent } from "../lib/sse";
import { useAuthStore } from "../store/auth";

const route = useRoute();
const auth = useAuthStore();
const runs = ref<RunSummary[]>([]);
const selected = ref<RunSummary | null>(null);
const events = ref<SseEvent[]>([]);
const streamStatus = ref("");
const error = ref("");

let controller: AbortController | null = null;

async function loadRuns() {
  error.value = "";
  try {
    const page = await listRuns();
    runs.value = page.items;
    const highlight = route.query.run as string | undefined;
    const initial = page.items.find((r) => r.run_id === highlight) ?? page.items[0];
    if (initial) await selectRun(initial);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load runs";
  }
}

async function selectRun(run: RunSummary) {
  controller?.abort();
  controller = new AbortController();
  selected.value = run;
  events.value = [];
  streamStatus.value = "connecting…";
  try {
    selected.value = await getRun(run.run_id);
  } catch {
    // keep the list-row summary
  }
  void streamRunEvents({
    runId: run.run_id,
    token: auth.token,
    signal: controller.signal,
    maxRetries: 10,
    onEvent: (event) => {
      events.value = [...events.value, event];
      streamStatus.value = "live";
      if (
        event.event === "RUN_COMPLETED" ||
        event.event === "RUN_FAILED" ||
        event.event === "APPROVAL_REQUESTED"
      ) {
        streamStatus.value = "finished";
        // Refresh detail + list so the displayed status follows the run.
        void getRun(run.run_id)
          .then((fresh) => {
            selected.value = fresh;
          })
          .catch(() => undefined);
        void listRuns()
          .then((page) => {
            runs.value = page.items;
          })
          .catch(() => undefined);
      }
    },
  }).catch(() => {
    if (!controller?.signal.aborted) streamStatus.value = "disconnected (reconnect exhausted)";
  });
}

async function cancelSelected() {
  if (!selected.value) return;
  error.value = "";
  try {
    selected.value = await cancelRun(selected.value.run_id);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Cancel failed";
  }
}

onMounted(loadRuns);
onUnmounted(() => controller?.abort());
</script>

<template>
  <h1>Runs</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <section class="card">
    <table>
      <thead>
        <tr><th>Run</th><th>Status</th><th>Created</th></tr>
      </thead>
      <tbody>
        <tr
          v-for="run in runs"
          :key="run.run_id"
        >
          <td>
            <button
              type="button"
              class="secondary mono"
              @click="selectRun(run)"
            >
              {{ run.run_id }}
            </button>
          </td>
          <td>{{ run.status }}</td>
          <td>{{ run.created_at }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="!runs.length">
      No runs yet. Create one in the Workspace.
    </p>
  </section>
  <section
    v-if="selected"
    class="card"
  >
    <h2>Run detail</h2>
    <p class="mono">
      {{ selected.run_id }} · {{ selected.status }}
    </p>
    <p>
      <button
        type="button"
        class="secondary"
        @click="cancelSelected"
      >
        Cancel run
      </button>
      <span class="mono"> stream: {{ streamStatus }}</span>
    </p>
    <h3>Events</h3>
    <ul>
      <li
        v-for="event in events"
        :key="event.id"
        class="mono"
      >
        #{{ event.id }} {{ event.event }} {{ JSON.stringify(event.data) }}
      </li>
    </ul>
    <p v-if="!events.length">
      Waiting for events…
    </p>
  </section>
</template>
