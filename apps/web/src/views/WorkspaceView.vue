<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError, createRun } from "../api/client";

const router = useRouter();
const requestText = ref("Inventory risk for SKU-1042 at IST-001");
const storeFilterText = ref("");
const idempotencyKey = ref(crypto.randomUUID());
const error = ref("");
const busy = ref(false);

function regenerateKey() {
  idempotencyKey.value = crypto.randomUUID();
}

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    const stores = storeFilterText.value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const run = await createRun({
      request_text: requestText.value,
      client_idempotency_key: idempotencyKey.value,
      store_filter: stores.length ? stores : undefined,
    });
    void router.push({ name: "runs", query: { run: run.run_id } });
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to create run";
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <h1>Workspace</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <form
    class="card"
    @submit.prevent="submit"
  >
    <label for="request">Request</label>
    <textarea
      id="request"
      v-model="requestText"
      rows="3"
    />
    <label for="stores">Store filter (comma-separated, optional)</label>
    <input
      id="stores"
      v-model="storeFilterText"
      placeholder="IST-001"
    >
    <label for="idem">Idempotency key</label>
    <input
      id="idem"
      v-model="idempotencyKey"
      class="mono"
    >
    <p>
      <button
        type="submit"
        :disabled="busy"
      >
        Create run
      </button>
      <button
        type="button"
        class="secondary"
        @click="regenerateKey"
      >
        New key
      </button>
    </p>
    <p class="mono">
      Retries with the same key return the existing run instead of duplicating work.
    </p>
  </form>
</template>
