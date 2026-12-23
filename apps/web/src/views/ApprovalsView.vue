<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import { ApiError, decideApproval, listApprovals, type Proposal } from "../api/client";
import { formatTime, transferTitle } from "../lib/run";
import { useStoreNames } from "../lib/stores";
import { useAuthStore } from "../store/auth";
import StockShelf from "./StockShelf.vue";
import WholeWords from "./WholeWords.vue";

const auth = useAuthStore();
const names = useStoreNames();
const proposals = ref<Proposal[] | null>(null);
const error = ref("");
const done = ref("");
const busyId = ref("");

const heading = computed(() => {
  if (!auth.isManager) return "Regional managers decide here";
  if (!proposals.value) return "Approvals";
  const count = proposals.value.length;
  if (count === 0) return "No transfer needs your decision";
  return count === 1 ? "1 transfer needs your decision" : `${count} transfers need your decision`;
});

function title({ payload }: Proposal): string {
  return transferTitle(
    {
      sku: payload.sku,
      sourceId: payload.source_store_id,
      targetId: payload.target_store_id,
      quantity: payload.quantity,
    },
    names.value,
  );
}

async function load() {
  try {
    proposals.value = await listApprovals(true);
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Failed to load approvals";
  }
}

async function decide(proposal: Proposal, decision: "APPROVED" | "REJECTED") {
  error.value = "";
  done.value = "";
  busyId.value = proposal.proposal_id;
  try {
    await decideApproval(proposal.proposal_id, decision, proposal.payload_hash);
    done.value =
      decision === "APPROVED"
        ? `Transfer approved. ${proposal.proposer_id} can follow the ERP request in Runs.`
        : "Transfer rejected. Nothing was sent to the ERP.";
    await load();
  } catch (err) {
    error.value = err instanceof ApiError ? err.detail : "Decision failed";
  } finally {
    busyId.value = "";
  }
}

onMounted(() => {
  // The API allows only managers to list approvals.
  if (auth.isManager) void load();
});
</script>

<template>
  <h1>{{ heading }}</h1>
  <div
    v-if="error"
    role="alert"
    class="alert"
  >
    {{ error }}
  </div>
  <div role="status">
    <p
      v-if="done"
      class="alert success"
    >
      {{ done }}
    </p>
  </div>
  <p v-if="!auth.isManager">
    You can follow your own requests in <RouterLink to="/runs">
      Runs
    </RouterLink>.
  </p>
  <section
    v-for="p in proposals ?? []"
    :key="p.proposal_id"
    class="card"
    :aria-labelledby="`title-${p.proposal_id}`"
  >
    <h2 :id="`title-${p.proposal_id}`">
      <WholeWords :text="title(p)" />
    </h2>
    <StockShelf
      v-if="p.stock"
      :source="p.stock.source"
      :target="p.stock.target"
      :source-id="p.payload.source_store_id"
      :target-id="p.payload.target_store_id"
      :quantity="p.payload.quantity"
      :sales-until="p.stock.sales_until"
      :names="names"
    />
    <p v-else>
      The stock figures of this request were not stored.
    </p>
    <dl class="facts">
      <div>
        <dt>Requested by</dt>
        <dd>{{ p.proposer_id }}</dd>
      </div>
      <div>
        <dt>Decide before</dt>
        <dd>{{ formatTime(p.expires_at) }}</dd>
      </div>
      <div>
        <dt>Policy rules</dt>
        <dd>{{ p.payload.policy_version }}</dd>
      </div>
    </dl>
    <div class="actions">
      <button
        type="button"
        :aria-describedby="`title-${p.proposal_id}`"
        :disabled="busyId === p.proposal_id || p.status !== 'PENDING'"
        @click="decide(p, 'APPROVED')"
      >
        Approve transfer
      </button>
      <button
        type="button"
        class="secondary"
        :aria-describedby="`title-${p.proposal_id}`"
        :disabled="busyId === p.proposal_id || p.status !== 'PENDING'"
        @click="decide(p, 'REJECTED')"
      >
        Reject transfer
      </button>
    </div>
    <p class="muted small">
      Approval allows one ERP request for exactly this quantity. It does not move stock by itself. If the stock data changes first, the request fails.
    </p>
    <details class="technical">
      <summary>Technical details</summary>
      <ul class="mono">
        <li>Proposal: {{ p.proposal_id }}</li>
        <li>Run: {{ p.run_id }}</li>
        <li>Payload hash: {{ p.payload_hash }}</li>
        <li>Stock data versions: source {{ p.payload.source_inventory_version }}, target {{ p.payload.target_inventory_version }}</li>
      </ul>
    </details>
  </section>
</template>
