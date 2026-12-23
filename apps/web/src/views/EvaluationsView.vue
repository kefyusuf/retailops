<script setup lang="ts">
import { onMounted, ref } from "vue";

import { ApiError, getEvaluations, type EvaluationReport } from "../api/client";

const report = ref<EvaluationReport | null>(null);
const error = ref("");

onMounted(async () => {
  try {
    report.value = await getEvaluations();
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load evaluation report";
  }
});
</script>

<template>
  <h1>Evaluations</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <template v-if="report">
    <p>
      Measured report <strong>{{ report.report_date }}</strong> ·
      {{ report.measurement_kind }} · cases: {{ report.case_count ?? "—" }}
    </p>
    <div
      v-if="report.live?.status === 'BLOCKED'"
      class="alert notice"
      role="status"
    >
      Live model measurement: <strong>BLOCKED</strong> — {{ report.live.reason }}
    </div>
    <section class="card">
      <h2>Quality gates (proposed thresholds)</h2>
      <div
        class="table-scroll"
        tabindex="0"
        role="region"
        aria-label="Quality gates"
      >
        <table>
          <thead><tr><th>Gate</th><th>Threshold</th><th>Actual</th><th>Status</th></tr></thead>
          <tbody>
            <tr
              v-for="gate in report.gates"
              :key="gate.name"
            >
              <td class="mono">
                {{ gate.name }}
              </td>
              <td>{{ gate.threshold.toFixed(2) }}</td>
              <td>{{ gate.actual === null ? "N/A" : gate.actual.toFixed(3) }}</td>
              <td :class="gate.status === 'PASS' ? 'ok' : 'bad'">
                {{ gate.status }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mono">
        Latency ms: {{ JSON.stringify(report.latency_ms) }}
      </p>
      <p class="mono">
        Baseline: {{ JSON.stringify(report.baseline) }}
      </p>
      <p class="mono">
        Restore drill: {{ JSON.stringify(report.restore_drill) }}
      </p>
    </section>
  </template>
  <p v-else-if="!error">
    Loading measured report…
  </p>
</template>
