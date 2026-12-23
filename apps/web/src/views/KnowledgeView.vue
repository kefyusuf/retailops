<script setup lang="ts">
import { onMounted, ref } from "vue";

import { ApiError, listDocuments, type DocumentMeta } from "../api/client";

const documents = ref<DocumentMeta[]>([]);
const error = ref("");

onMounted(async () => {
  try {
    documents.value = await listDocuments();
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load documents";
  }
});
</script>

<template>
  <h1>Knowledge</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <p>Active policy documents visible to your role and regions. Retrieval filters scope on the server.</p>
  <section class="card">
    <div
      class="table-scroll"
      tabindex="0"
      role="region"
      aria-label="Policy documents"
    >
      <table>
        <thead>
          <tr><th>Document</th><th>Policy</th><th>Lang</th><th>Rev</th><th>Scope</th><th>Chunks</th></tr>
        </thead>
        <tbody>
          <tr
            v-for="doc in documents"
            :key="doc.document_id"
          >
            <td>{{ doc.title }}<br><span class="mono">{{ doc.document_id }}</span></td>
            <td class="mono">
              {{ doc.policy_key }}
            </td>
            <td>{{ doc.language }}</td>
            <td>{{ doc.revision }}</td>
            <td>{{ doc.regions.join(", ") }} · {{ doc.roles.join(", ") }}</td>
            <td>{{ doc.chunk_count }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="!documents.length">
      No active documents in your scope.
    </p>
  </section>
</template>
