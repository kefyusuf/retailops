<script setup lang="ts">
import type { EvidenceRecord, Finding } from "../api/client";
import { formatDays, formatPercentChange } from "../lib/ratio";
import { storeName, type StoreNames } from "../lib/run";

const props = withDefaults(
  defineProps<{
    findings: Finding[];
    evidence: EvidenceRecord[];
    status: string;
    names?: StoreNames;
  }>(),
  { names: () => ({}) },
);

const TITLES: Record<string, string> = {
  inventory_risk: "Stock coverage",
  sales_decline: "Sales change",
  proposal_candidate: "Transfer suggestion",
  policy_evidence: "Policy sources",
  policy_decision: "Policy check",
  policy_abstention: "No policy answer",
  policy_unavailable: "Policy unavailable",
  insufficient_evidence: "Insufficient evidence",
  error: "Error",
};

const SOURCES: Record<string, string> = {
  get_store_inventory: "Stock query",
  get_sales_metrics: "Sales query",
  compare_store_sales: "Sales comparison",
  calculate_stock_transfer: "Transfer calculation",
  search_company_policies: "Policy search",
};

const DECISIONS: Record<string, string> = {
  eligible_for_approval: "The request can go to a regional manager for approval",
  not_eligible: "The request cannot go to a regional manager",
  abstain: "The rules gave no answer",
};

const UNFINISHED = ["PENDING", "RUNNING"];

interface Citation {
  chunk_id: string;
  policy_key: string;
  revision: number;
  heading_path: string;
}

function citations(finding: Finding): Citation[] {
  return (finding.data.citations as Citation[] | undefined) ?? [];
}

function sources(finding: Finding): EvidenceRecord[] {
  return finding.evidence_ids.flatMap((id) => props.evidence.filter((r) => r.evidence_id === id));
}

function sourceTitle({ source_id, payload }: EvidenceRecord): string {
  const name = SOURCES[source_id] ?? source_id;
  if (payload.result_code !== "OK") return `${name}, failed (${payload.result_code})`;
  return payload.data_as_of ? `${name}, data as of ${String(payload.data_as_of).slice(0, 10)}` : name;
}

function codes(finding: Finding): string {
  return ((finding.data.reason_codes as string[] | undefined) ?? []).join(", ");
}

function summary({ type, data }: Finding): string {
  const place = `${data.sku} at ${storeName(data.store_id, props.names)}`;
  switch (type) {
    case "inventory_risk": {
      const days = formatDays(data.coverage_days);
      return days
        ? `${place}: ${data.available_units} units in stock, enough for ${days}.`
        : `${place}: ${data.available_units} units in stock. Coverage could not be calculated (${data.coverage_status}).`;
    }
    case "sales_decline": {
      const change = formatPercentChange(data.relative_change);
      const units = `${data.current_units} units in the last 7 days, ${data.previous_units} in the 7 days before`;
      const incomplete = data.complete === false ? " Sales data for these periods is incomplete." : "";
      return `${place}: ${change ?? "change could not be calculated"} (${units}).${incomplete}`;
    }
    case "proposal_candidate":
      return `Move ${data.suggested_quantity} units of ${data.sku} from ${storeName(data.source_store_id, props.names)} to ${storeName(data.target_store_id, props.names)}.`;
    case "policy_decision":
      return `${DECISIONS[String(data.decision)] ?? data.decision} (${data.rule_version}).`;
    case "policy_abstention":
      return String(data.reason ?? "");
    case "error":
      return String(data.code ?? "");
    default:
      return String(data.detail ?? "");
  }
}
</script>

<template>
  <section aria-labelledby="findings-heading">
    <h2 id="findings-heading">
      Findings
    </h2>
    <article
      v-for="finding in findings"
      :key="finding.evidence_id"
      class="finding"
    >
      <h3>{{ TITLES[finding.type] ?? finding.type }}</h3>
      <p v-if="summary(finding)">
        {{ summary(finding) }}
      </p>
      <p v-if="codes(finding)">
        Reasons: {{ codes(finding) }}
      </p>
      <ul v-if="citations(finding).length">
        <li
          v-for="citation in citations(finding)"
          :key="citation.chunk_id"
        >
          {{ citation.policy_key }} (revision {{ citation.revision }}): {{ citation.heading_path }}
        </li>
      </ul>
      <p
        v-if="finding.hypothesis"
        class="hypothesis"
      >
        <strong>Hypothesis:</strong> {{ finding.data.interpretation }}
      </p>
      <details
        v-for="source in sources(finding)"
        :key="source.evidence_id"
      >
        <summary>{{ sourceTitle(source) }}</summary>
        <p class="mono">
          {{ source.evidence_id }}
        </p>
        <pre>{{ JSON.stringify({ arguments: source.payload.arguments, result: source.payload.result }, null, 2) }}</pre>
      </details>
    </article>
    <p v-if="!findings.length">
      {{ UNFINISHED.includes(status) ? "Findings appear when the run finishes." : "No findings were recorded for this run." }}
    </p>
  </section>
</template>
