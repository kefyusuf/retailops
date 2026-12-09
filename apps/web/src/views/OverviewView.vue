<script setup lang="ts">
import { onMounted, ref } from "vue";

import { ApiError, getHealth, type HealthStatus } from "../api/client";
import { useAuthStore } from "../store/auth";

const auth = useAuthStore();
const live = ref<HealthStatus | null>(null);
const ready = ref<HealthStatus | null>(null);
const error = ref("");

onMounted(async () => {
  try {
    [live.value, ready.value] = await Promise.all([getHealth("live"), getHealth("ready")]);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Health check failed";
  }
});
</script>

<template>
  <h1>Overview</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <div class="grid">
    <section class="card">
      <h2>API liveness</h2>
      <p
        v-if="live"
        class="ok"
      >
        {{ live.status }}
      </p>
      <p v-else>
        pending…
      </p>
    </section>
    <section class="card">
      <h2>Readiness</h2>
      <p v-if="ready">
        <span :class="ready.status === 'ready' ? 'ok' : 'bad'">{{ ready.status }}</span>
      </p>
      <ul v-if="ready?.checks">
        <li
          v-for="(value, key) in ready.checks"
          :key="key"
        >
          {{ key }}: {{ value }}
        </li>
      </ul>
    </section>
    <section class="card">
      <h2>Signed in</h2>
      <p>{{ auth.userId }} · {{ auth.role }}</p>
      <p>Regions: {{ auth.regions.join(", ") }}</p>
      <p class="mono">
        Scope is enforced by the API on every request.
      </p>
    </section>
  </div>
  <section class="card">
    <h2>Demonstration flows</h2>
    <ol>
      <li>Workspace — create an inventory-risk or transfer run.</li>
      <li>Runs — watch streamed events with reconnect.</li>
      <li>Approvals — a regional manager decides (never the proposer).</li>
      <li>Knowledge + Evaluations — scoped policy evidence and measured gates.</li>
    </ol>
  </section>
</template>
