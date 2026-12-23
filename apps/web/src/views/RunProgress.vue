<script setup lang="ts">
import { computed } from "vue";

import type { ProposalRef, RunDetail } from "../api/client";
import { formatTime, stoppedByPolicy, transferOf } from "../lib/run";

const props = defineProps<{ run: RunDetail }>();

type State = "done" | "waiting" | "todo" | "stopped";
interface Step {
  title: string;
  text?: string;
  state: State;
  requestId?: string;
}

const FAILURES: Record<string, string> = {
  stale_proposal: "Stock data changed after the suggestion, so the old numbers were not used.",
  conflict: "Another open request in the ERP blocked this one.",
  stale_policy: "The policy rules changed after the suggestion.",
};

function analysisStep({ status, findings, proposals }: RunDetail): Step {
  if (!findings.length && !proposals.length) {
    if (status === "PENDING") return { title: "Waiting to start", state: "waiting" };
    if (status === "RUNNING") return { title: "Analysis is running", state: "waiting" };
    if (status === "CANCELLED") return { title: "Run cancelled", state: "stopped" };
  }
  if (status === "FAILED" && !proposals.length) return { title: "Analysis failed", state: "stopped" };
  return { title: "Analysis finished", state: "done" };
}

function decisionStep({ status, decision, expires_at }: ProposalRef): Step {
  if (decision) {
    const approved = decision.decision === "APPROVED";
    const time = formatTime(decision.decided_at);
    return {
      title: `${approved ? "Approved" : "Rejected"} by ${decision.approver_id}`,
      text: approved ? time : `${time}. Nothing was sent to the ERP.`,
      state: approved ? "done" : "stopped",
    };
  }
  if (status === "PENDING") {
    return {
      title: "Waiting for a manager",
      text: `A regional manager must decide before ${formatTime(expires_at)}.`,
      state: "waiting",
    };
  }
  return status === "EXPIRED"
    ? { title: "The suggestion expired without a decision", state: "stopped" }
    : { title: "The suggestion was closed without a decision", state: "stopped" };
}

function requestStep(proposal: ProposalRef, outcome: string | null): Step | null {
  const { status, decision, transfer } = proposal;
  if (status === "PENDING") {
    return { title: "ERP request", text: "Created only after approval.", state: "todo" };
  }
  if (decision?.decision !== "APPROVED") return null;
  if (transfer?.status === "VERIFIED") {
    return {
      title: "ERP request created",
      text: "It was read back from the ERP and matches. A request does not move stock by itself.",
      state: "done",
      requestId: transfer.request_id ?? undefined,
    };
  }
  // An approval that failed its checks closes the proposal without an attempt.
  if (transfer?.status === "FAILED" || status === "SUPERSEDED") {
    return {
      title: "ERP request failed",
      text: FAILURES[outcome ?? ""] ?? "No ERP request was confirmed.",
      state: "stopped",
    };
  }
  if (transfer?.status === "RECONCILING") {
    return { title: "ERP request", text: "The ERP result is unclear and is being checked.", state: "waiting" };
  }
  return { title: "ERP request", text: "It has not been confirmed yet.", state: "waiting" };
}

const steps = computed<Step[]>(() => {
  const { run } = props;
  const list: (Step | null)[] = [analysisStep(run)];
  const transfer = transferOf(run);
  if (transfer && run.proposals.length) {
    list.push({ title: "Transfer suggested", text: `${transfer.quantity} units of ${transfer.sku}`, state: "done" });
  } else if (transfer && stoppedByPolicy(run)) {
    list.push({ title: "Stopped by the policy check", text: "No manager was asked to approve it.", state: "stopped" });
  }
  for (const proposal of run.proposals) {
    list.push(decisionStep(proposal), requestStep(proposal, run.outcome));
  }
  return list.filter((step) => step !== null);
});
</script>

<template>
  <section aria-labelledby="progress-heading">
    <h2 id="progress-heading">
      Progress
    </h2>
    <ol class="steps">
      <li
        v-for="step in steps"
        :key="step.title"
        :class="step.state"
      >
        <strong>{{ step.title }}</strong>
        <div
          v-if="step.text"
          class="muted"
        >
          {{ step.text }}
        </div>
        <div
          v-if="step.requestId"
          class="mono"
        >
          Request number: {{ step.requestId }}
        </div>
      </li>
    </ol>
  </section>
</template>
