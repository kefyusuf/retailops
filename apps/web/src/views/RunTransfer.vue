<script setup lang="ts">
import type { ProposalRef } from "../api/client";

defineProps<{ proposals: ProposalRef[] }>();

function decisionText({ status, decision }: ProposalRef): string {
  if (decision) {
    const verb = decision.decision === "APPROVED" ? "Approved" : "Rejected";
    // The API sends UTC timestamps.
    const time = decision.decided_at.slice(0, 16).replace("T", " ");
    return `${verb} by ${decision.approver_id} on ${time} UTC.`;
  }
  if (status === "PENDING") return "Waiting for a manager's decision.";
  if (status === "EXPIRED") return "The proposal expired without a decision.";
  return "The proposal was closed without a decision.";
}

function transferText({ status, decision, transfer }: ProposalRef): string {
  if (decision?.decision !== "APPROVED") return "";
  if (transfer?.status === "VERIFIED") {
    return "The request was created in the ERP. It does not move stock by itself.";
  }
  // An approval that failed its checks closes the proposal without an attempt.
  if (transfer?.status === "FAILED" || status === "SUPERSEDED") {
    return "The transfer request failed.";
  }
  if (transfer?.status === "RECONCILING") {
    return "The ERP result is unclear and is being checked.";
  }
  return "The transfer request has not been confirmed yet.";
}
</script>

<template>
  <section
    v-if="proposals.length"
    aria-labelledby="transfer-heading"
  >
    <h3 id="transfer-heading">
      Transfer request
    </h3>
    <article
      v-for="proposal in proposals"
      :key="proposal.proposal_id"
      class="finding"
    >
      <p>{{ decisionText(proposal) }}</p>
      <p v-if="transferText(proposal)">
        {{ transferText(proposal) }}
      </p>
      <p
        v-if="proposal.transfer?.request_id"
        class="mono"
      >
        Request number: {{ proposal.transfer.request_id }}
      </p>
      <p class="mono">
        Proposal: {{ proposal.proposal_id }}
      </p>
    </article>
  </section>
</template>
