<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import {
  ApiError,
  getEvaluations,
  getHealth,
  getRun,
  listApprovals,
  listRuns,
  type EvaluationReport,
  type HealthStatus,
  type RunDetail,
  type RunSummary,
} from "../api/client";
import { formatDays } from "../lib/ratio";
import { headline, stoppedByPolicy, storeName, transferOf } from "../lib/run";
import { useStoreNames } from "../lib/stores";
import { useAuthStore } from "../store/auth";
import RunTable from "./RunTable.vue";
import StatusPill from "./StatusPill.vue";
import StockShelf from "./StockShelf.vue";
import WholeWords from "./WholeWords.vue";

const RECENT = 5;

const auth = useAuthStore();
const names = useStoreNames();
const runs = ref<RunSummary[]>([]);
const details = ref<RunDetail[]>([]);
const pending = ref(0);
const report = ref<EvaluationReport | null>(null);
const health = ref<HealthStatus | null>(null);
const loaded = ref(false);
const error = ref("");

/** The newest run with a transfer suggestion, or else the newest run. */
const main = computed(
  () => details.value.find((d) => transferOf(d) && !stoppedByPolicy(d)) ?? details.value[0] ?? null,
);
const transfer = computed(() => (main.value ? transferOf(main.value) : null));

const hero = computed<{ title: string; text: string }>(() => {
  if (pending.value) {
    return {
      title: pending.value === 1 ? "1 transfer needs your decision" : `${pending.value} transfers need your decision`,
      text: "Nothing is sent to the ERP before you approve it.",
    };
  }
  const run = main.value;
  if (!run) {
    return runs.value.length
      ? { title: "Your recent runs", text: "The details of these runs could not be loaded." }
      : {
          title: "Start your first run",
          text: "Ask about stock, sales or a transfer between two stores. The answer shows the data behind it.",
        };
  }
  const suggestion = transfer.value;
  if (suggestion && !stoppedByPolicy(run)) {
    const target = storeName(suggestion.targetId, names.value);
    const units = `${suggestion.quantity} units`;
    if (run.proposals.some((p) => p.status === "EXECUTED")) {
      return {
        title: `${units} of ${suggestion.sku} are requested for ${target}`,
        text: "The request is in the ERP. It does not move stock by itself.",
      };
    }
    const days = formatDays(suggestion.stock?.target.days_now);
    if (run.status === "WAITING_FOR_APPROVAL" && days) {
      return {
        title: `${target} has ${days} of ${suggestion.sku} left`,
        text: `A transfer of ${units} from ${storeName(suggestion.sourceId, names.value)} is waiting for a regional manager.`,
      };
    }
  }
  return { title: headline(run, names.value), text: `You asked: “${run.request_text}”` };
});

const passed = computed(() => report.value?.gates.filter((g) => g.status === "PASS").length ?? 0);

async function loadRuns() {
  try {
    runs.value = (await listRuns()).items.slice(0, RECENT);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load your runs";
    return;
  }
  const results = await Promise.allSettled(runs.value.map((r) => getRun(r.run_id)));
  details.value = results.flatMap((r) => (r.status === "fulfilled" ? [r.value] : []));
}

async function loadPending() {
  // The API allows only managers to list approvals.
  if (!auth.isManager) return;
  try {
    pending.value = (await listApprovals(true)).length;
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load approvals";
  }
}

onMounted(async () => {
  getEvaluations()
    .then((value) => (report.value = value))
    .catch(() => undefined);
  getHealth("ready")
    .then((value) => (health.value = value))
    .catch(() => (health.value = { status: "unavailable" }));
  await Promise.all([loadRuns(), loadPending()]);
  loaded.value = true;
});
</script>

<template>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <h1 v-if="!loaded || error">
    Overview
  </h1>
  <section
    v-else
    class="card hero"
  >
    <div>
      <StatusPill
        v-if="main && !pending"
        :status="main.status"
      />
      <h1><WholeWords :text="hero.title" /></h1>
      <p class="muted">
        {{ hero.text }}
      </p>
      <RouterLink
        v-if="pending"
        class="button"
        to="/approvals"
      >
        Open approvals
      </RouterLink>
      <RouterLink
        v-else-if="main"
        class="button"
        :to="{ name: 'runs', query: { run: main.run_id } }"
      >
        See the analysis
      </RouterLink>
      <RouterLink
        v-else-if="!runs.length"
        class="button"
        to="/workspace"
      >
        Open the Workspace
      </RouterLink>
    </div>
    <StockShelf
      v-if="!pending && transfer?.stock"
      :source="transfer.stock.source"
      :target="transfer.stock.target"
      :source-id="transfer.sourceId"
      :target-id="transfer.targetId"
      :quantity="transfer.quantity"
      :sales-until="transfer.stock.salesUntil"
      :names="names"
    />
  </section>
  <section
    v-if="runs.length"
    class="card"
  >
    <h2>Your recent runs</h2>
    <RunTable
      :runs="runs"
      label="Your recent runs"
    />
  </section>
  <section
    v-if="report?.gates.length"
    class="note"
  >
    <h2>{{ passed }} of {{ report.gates.length }} quality gates pass</h2>
    <p class="muted">
      Report {{ report.report_date }}: {{ report.measurement_kind }}. The gates do not measure the quality of a live model.
      <RouterLink to="/evaluations">
        See the gates
      </RouterLink>
    </p>
  </section>
  <p
    v-if="health"
    class="muted small"
  >
    System status: {{ health.status }}<template v-if="health.checks">
      ({{ Object.entries(health.checks).map(([name, state]) => `${name}: ${state}`).join(", ") }})
    </template>
  </p>
</template>
