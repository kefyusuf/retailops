<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

import {
  ApiError,
  cancelRun,
  getRun,
  getRunEvidence,
  type EvidenceRecord,
  type RunDetail,
} from "../api/client";
import { formatTime, headline, transferOf } from "../lib/run";
import { streamRunEvents, type SseEvent } from "../lib/sse";
import { useStoreNames } from "../lib/stores";
import { useAuthStore } from "../store/auth";
import RunFindings from "./RunFindings.vue";
import RunProgress from "./RunProgress.vue";
import StatusPill from "./StatusPill.vue";
import StockShelf from "./StockShelf.vue";
import WholeWords from "./WholeWords.vue";

// The parent sets a key per run, so one instance shows one run only.
const props = defineProps<{ runId: string }>();

const auth = useAuthStore();
const names = useStoreNames();
const run = ref<RunDetail | null>(null);
const evidence = ref<EvidenceRecord[]>([]);
const events = ref<SseEvent[]>([]);
const streamStatus = ref("connecting…");
const error = ref("");
const controller = new AbortController();

// The API rejects a cancellation in every other status.
const canCancel = computed(() =>
  ["PENDING", "WAITING_FOR_APPROVAL"].includes(run.value?.status ?? ""),
);
const transfer = computed(() => (run.value ? transferOf(run.value) : null));

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.detail : fallback;
}

async function load() {
  try {
    run.value = await getRun(props.runId);
  } catch (err) {
    error.value = message(err, "Failed to load the run");
    return;
  }
  // Findings stay readable when their sources cannot be loaded.
  try {
    evidence.value = (await getRunEvidence(props.runId)).items;
  } catch {
    error.value = "Failed to load the sources of the findings";
  }
}

function follow() {
  streamRunEvents({
    runId: props.runId,
    token: auth.token,
    signal: controller.signal,
    maxRetries: 10,
    onEvent: (event) => {
      events.value = [...events.value, event];
      streamStatus.value = "live";
      if (["RUN_COMPLETED", "RUN_FAILED", "APPROVAL_REQUESTED"].includes(event.event)) void load();
    },
  })
    .then(() => {
      if (controller.signal.aborted) return;
      streamStatus.value = "finished";
      // A rejection or cancellation has no event of its own.
      void load();
    })
    .catch(() => {
      if (!controller.signal.aborted) streamStatus.value = "disconnected (reconnect exhausted)";
    });
}

async function cancel() {
  error.value = "";
  try {
    await cancelRun(props.runId);
    await load();
  } catch (err) {
    error.value = message(err, "Cancel failed");
  }
}

onMounted(async () => {
  await load();
  if (!controller.signal.aborted) follow();
});
onUnmounted(() => controller.abort());
</script>

<template>
  <p>
    <RouterLink to="/runs">
      All runs
    </RouterLink>
  </p>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <template v-if="run">
    <div role="status">
      <StatusPill :status="run.status" />
    </div>
    <h1 class="result">
      <WholeWords :text="headline(run, names)" />
    </h1>
    <p class="muted lead">
      You asked: “{{ run.request_text }}” on {{ formatTime(run.created_at) }}.
    </p>
    <div class="columns">
      <div class="column-main">
        <section
          v-if="transfer?.stock"
          class="card"
        >
          <h2>Stock now and after the move</h2>
          <StockShelf
            :source="transfer.stock.source"
            :target="transfer.stock.target"
            :source-id="transfer.sourceId"
            :target-id="transfer.targetId"
            :quantity="transfer.quantity"
            :sales-until="transfer.stock.salesUntil"
            :names="names"
          />
        </section>
        <RunFindings
          class="card"
          :findings="run.findings"
          :evidence="evidence"
          :status="run.status"
          :names="names"
        />
      </div>
      <aside class="column-side">
        <RunProgress :run="run" />
        <button
          v-if="canCancel"
          type="button"
          class="secondary"
          @click="cancel"
        >
          Cancel run
        </button>
      </aside>
    </div>
    <details class="technical">
      <summary>Technical details</summary>
      <ul class="mono">
        <li>Run: {{ run.run_id }}</li>
        <li>Status: {{ run.status }}</li>
        <li v-if="run.outcome">
          Outcome: {{ run.outcome }}
        </li>
        <li>stream: {{ streamStatus }}</li>
        <li
          v-for="proposal in run.proposals"
          :key="proposal.proposal_id"
        >
          Proposal: {{ proposal.proposal_id }} {{ proposal.status }}
        </li>
        <li
          v-for="item in run.findings"
          :key="item.evidence_id"
        >
          Finding: {{ item.evidence_id }} {{ item.type }}
        </li>
      </ul>
      <h2>Events</h2>
      <ul class="mono">
        <li
          v-for="event in events"
          :key="event.id"
        >
          #{{ event.id }} {{ event.event }} {{ JSON.stringify(event.data) }}
        </li>
      </ul>
      <p v-if="!events.length">
        Waiting for events…
      </p>
    </details>
  </template>
</template>
