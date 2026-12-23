import type { Finding, RunDetail, StoreStock } from "../api/client";
import { formatDays, formatPercentChange, parseRatio } from "./ratio";

/** Store names by id. The ERP may be unavailable, so every use falls back to the id. */
export type StoreNames = Record<string, string>;

export type Tone = "ok" | "warn" | "bad" | "neutral";

const STATUS: Record<string, { text: string; tone: Tone }> = {
  PENDING: { text: "Waiting to start", tone: "neutral" },
  RUNNING: { text: "Running", tone: "neutral" },
  WAITING_FOR_APPROVAL: { text: "Waiting for approval", tone: "warn" },
  RECONCILING: { text: "Checking the ERP result", tone: "warn" },
  COMPLETED: { text: "Completed", tone: "ok" },
  FAILED: { text: "Failed", tone: "bad" },
  REJECTED: { text: "Rejected", tone: "warn" },
  CANCELLED: { text: "Cancelled", tone: "neutral" },
};

const WITHOUT_RESULT: Record<string, string> = {
  PENDING: "The request is waiting to start",
  RUNNING: "The analysis is running",
  CANCELLED: "The run was cancelled",
  FAILED: "The run could not finish",
};

export function statusLabel(status: string): { text: string; tone: Tone } {
  return STATUS[status] ?? { text: status, tone: "neutral" };
}

export function storeName(id: unknown, names: StoreNames): string {
  return names[String(id)] ?? String(id);
}

/** Time in the zone of the reader, or in `timeZone`. The zone is always shown. */
export function formatTime(value: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
    timeZone,
  }).format(new Date(value));
}

/** A business date has no time, so it must not shift with the zone of the reader. */
export function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(value));
}

export interface Transfer {
  sku: string;
  sourceId: string;
  targetId: string;
  quantity: number;
  stock: { source: StoreStock; target: StoreStock; salesUntil: string } | null;
}

/** The transfer suggestion of a run. Runs of v0.3.0 and earlier have no stock figures. */
export function transferOf(run: RunDetail): Transfer | null {
  const data = run.findings.find((f) => f.type === "proposal_candidate")?.data;
  if (!data?.suggested_quantity) return null;
  const source = data.source_stock as StoreStock | null | undefined;
  const target = data.target_stock as StoreStock | null | undefined;
  return {
    sku: String(data.sku),
    sourceId: String(data.source_store_id),
    targetId: String(data.target_store_id),
    quantity: Number(data.suggested_quantity),
    stock: source && target ? { source, target, salesUntil: String(data.window_end) } : null,
  };
}

/** True when the policy check kept a suggested transfer from becoming a proposal. */
export function stoppedByPolicy(run: RunDetail): boolean {
  // An approved run checks the policy again; a proposal proves that the first check passed.
  if (run.proposals.length) return false;
  return run.findings.some(
    ({ type, data }) =>
      type === "policy_abstention" ||
      type === "policy_unavailable" ||
      (type === "policy_decision" && data.decision !== "eligible_for_approval"),
  );
}

export function transferTitle(t: Omit<Transfer, "stock">, names: StoreNames): string {
  return `Move ${t.quantity} units of ${t.sku} from ${storeName(t.sourceId, names)} to ${storeName(t.targetId, names)}`;
}

function salesHeadline({ data }: Finding, place: string): string {
  const change = parseRatio(data.relative_change);
  if (change === null) return `The sales change of ${place} could not be calculated`;
  if (change === 0) return `Sales of ${place} did not change`;
  const percent = formatPercentChange(data.relative_change)!.replace(/^[+-]/, "");
  return `Sales of ${place} ${change < 0 ? "fell" : "rose"} by ${percent}`;
}

/** The result of a run in one plain sentence. */
export function headline(run: RunDetail, names: StoreNames): string {
  const find = (type: string) => run.findings.find((f) => f.type === type);
  const placeOf = ({ data }: Finding) => `${data.sku} at ${storeName(data.store_id, names)}`;

  const transfer = transferOf(run);
  if (transfer) {
    return stoppedByPolicy(run)
      ? `The policy check stopped the move of ${transfer.quantity} units of ${transfer.sku}`
      : transferTitle(transfer, names);
  }
  const sales = find("sales_decline");
  if (sales) return salesHeadline(sales, placeOf(sales));
  const risk = find("inventory_risk");
  if (risk) {
    const days = formatDays(risk.data.coverage_days);
    return days
      ? `${storeName(risk.data.store_id, names)} has ${days} of ${risk.data.sku} left`
      : `The stock coverage of ${placeOf(risk)} could not be calculated`;
  }
  if (WITHOUT_RESULT[run.status]) return WITHOUT_RESULT[run.status]!;
  if (find("proposal_candidate") || find("policy_decision")) return "No transfer is suggested";
  if (find("policy_evidence")) return "Related company policies were found";
  return run.findings.length ? "There is not enough information for an answer" : "The run has no findings";
}
