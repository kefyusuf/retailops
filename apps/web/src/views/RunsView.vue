<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";

import {
  ApiError,
  cancelRun,
  getRun,
  getRunEvidence,
  listRuns,
  type EvidenceRecord,
  type RunDetail,
  type RunSummary,
} from "../api/client";
import { streamRunEvents, type SseEvent } from "../lib/sse";
import { useAuthStore } from "../store/auth";
import RunFindings from "./RunFindings.vue";
import RunTransfer from "./RunTransfer.vue";

const route = useRoute();
const auth = useAuthStore();
const runs = ref<RunSummary[]>([]);
const selected = ref<RunSummary | null>(null);
const detail = ref<RunDetail | null>(null);
const evidence = ref<EvidenceRecord[]>([]);
const events = ref<SseEvent[]>([]);
const streamStatus = ref("");
const error = ref("");

// The API rejects a cancellation in every other status.
const canCancel = computed(() =>
  ["PENDING", "WAITING_FOR_APPROVAL"].includes(selected.value?.status ?? ""),
);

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

async function loadDetail(runId: string) {
  const fresh = await getRun(runId);
  // A slow answer must not replace a run selected in the meantime.
  if (selected.value?.run_id !== runId) return;
  selected.value = fresh;
  detail.value = fresh;
  // Findings stay readable when their sources cannot be loaded.
  try {
    const { items } = await getRunEvidence(runId);
    if (selected.value?.run_id === runId) evidence.value = items;
  } catch {
    if (selected.value?.run_id === runId) error.value = "Failed to load the sources of the findings";
  }
}

/** Reload detail + list so the displayed status follows the run. */
function refresh(runId: string, signal: AbortSignal) {
  void loadDetail(runId).catch(() => {
    if (!signal.aborted) error.value = "Failed to load run findings";
  });
  void listRuns()
    .then((page) => {
      runs.value = page.items;
    })
    .catch(() => undefined);
}

async function selectRun(run: RunSummary) {
  controller?.abort();
  error.value = "";
  const current = new AbortController();
  controller = current;
  selected.value = run;
  detail.value = null;
  evidence.value = [];
  events.value = [];
  streamStatus.value = "connecting…";
  try {
    await loadDetail(run.run_id);
  } catch (err) {
    // Keep the list-row summary, but say that the findings are missing.
    if (!current.signal.aborted) {
      error.value = err instanceof ApiError ? err.detail : "Failed to load run findings";
    }
  }
  if (current.signal.aborted) return;
  void streamRunEvents({
    runId: run.run_id,
    token: auth.token,
    signal: current.signal,
    maxRetries: 10,
    onEvent: (event) => {
      events.value = [...events.value, event];
      streamStatus.value = "live";
      if (
        event.event === "RUN_COMPLETED" ||
        event.event === "RUN_FAILED" ||
        event.event === "APPROVAL_REQUESTED"
      ) {
        refresh(run.run_id, current.signal);
      }
    },
  })
    .then(() => {
      if (current.signal.aborted) return;
      streamStatus.value = "finished";
      // A rejection or cancellation has no event of its own.
      refresh(run.run_id, current.signal);
    })
    .catch(() => {
      if (!current.signal.aborted) streamStatus.value = "disconnected (reconnect exhausted)";
    });
}

async function cancelSelected() {
  if (!selected.value) return;
  error.value = "";
  try {
    const cancelled = await cancelRun(selected.value.run_id);
    selected.value = cancelled;
    await loadDetail(cancelled.run_id);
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
    <div
      class="table-scroll"
      tabindex="0"
      role="region"
      aria-label="Runs"
    >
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
    </div>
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
        v-if="canCancel"
        type="button"
        class="secondary"
        @click="cancelSelected"
      >
        Cancel run
      </button>
      <span class="mono"> stream: {{ streamStatus }}</span>
    </p>
    <RunFindings
      v-if="detail"
      :findings="detail.findings"
      :evidence="evidence"
      :status="detail.status"
    />
    <RunTransfer
      v-if="detail"
      :proposals="detail.proposals"
    />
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
