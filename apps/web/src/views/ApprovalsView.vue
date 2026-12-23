<script setup lang="ts">
import { onMounted, ref } from "vue";

import {
  ApiError,
  decideApproval,
  listApprovals,
  type Proposal,
} from "../api/client";
import { useAuthStore } from "../store/auth";

const auth = useAuthStore();
const proposals = ref<Proposal[]>([]);
const error = ref("");
const busyId = ref("");

async function load() {
  error.value = "";
  try {
    proposals.value = auth.isManager ? await listApprovals(true) : await listApprovals(false);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load approvals";
  }
}

async function decide(proposal: Proposal, decision: "APPROVED" | "REJECTED") {
  error.value = "";
  busyId.value = proposal.proposal_id;
  try {
    await decideApproval(proposal.proposal_id, decision, proposal.payload_hash);
    await load();
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Decision failed";
  } finally {
    busyId.value = "";
  }
}

onMounted(load);
</script>

<template>
  <h1>Approvals</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <p v-if="!auth.isManager">
    Approval decisions belong to regional managers. Your visible proposals are
    listed read-only; the API enforces the same rule server-side.
  </p>
  <section class="card">
    <div
      class="table-scroll"
      tabindex="0"
      role="region"
      aria-label="Approvals"
    >
      <table>
        <thead>
          <tr>
            <th>Proposal</th><th>Transfer</th><th>Qty</th><th>Status</th><th>Expires</th><th v-if="auth.isManager">
              Decision
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="p in proposals"
            :key="p.proposal_id"
          >
            <td class="mono">
              {{ p.proposal_id }}<br>{{ p.run_id }}
            </td>
            <td>{{ p.payload.sku }}: {{ p.payload.source_store_id }} → {{ p.payload.target_store_id }}</td>
            <td>{{ p.payload.quantity }}</td>
            <td>{{ p.status }}</td>
            <td>{{ p.expires_at }}</td>
            <td v-if="auth.isManager">
              <button
                type="button"
                :disabled="busyId === p.proposal_id || p.status !== 'PENDING'"
                @click="decide(p, 'APPROVED')"
              >
                Approve
              </button>
              <button
                type="button"
                class="secondary"
                :disabled="busyId === p.proposal_id || p.status !== 'PENDING'"
                @click="decide(p, 'REJECTED')"
              >
                Reject
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="!proposals.length">
      No proposals visible in your scope.
    </p>
  </section>
</template>
