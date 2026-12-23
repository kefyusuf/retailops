import { useAuthStore } from "../store/auth";

export class ApiError extends Error {
  status: number;
  code: string;
  detail: string;
  constructor(status: number, code: string, detail: string) {
    super(detail);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const auth = useAuthStore();
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (init.body) headers["Content-Type"] = "application/json";
  if (auth.token) headers["Authorization"] = `Bearer ${auth.token}`;
  const response = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    let code = "ERROR";
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      code = String(body.code ?? code);
      detail = String(body.detail ?? detail);
    } catch {
      // keep defaults for non-JSON errors
    }
    throw new ApiError(response.status, code, detail);
  }
  return (await response.json()) as T;
}

export interface HealthStatus {
  status: string;
  checks?: Record<string, string>;
}

export interface TokenResponse {
  access_token: string;
  expires_at: string;
  user_id: string;
  role: string;
  regions: string[];
}

export interface RunSummary {
  run_id: string;
  status: string;
  outcome: string | null;
  request_text: string;
  request_digest: string | null;
  created_at: string;
}

export interface StoreStock {
  units_now: number;
  sold_in_window: number;
  units_after: number;
  days_now: string | null;
  days_after: string | null;
}

export interface Store {
  store_id: string;
  name: string;
}

export interface Finding {
  evidence_id: string;
  type: string;
  hypothesis: boolean;
  data: Record<string, unknown>;
  evidence_ids: string[];
}

export interface EvidenceRecord {
  evidence_id: string;
  source_type: string;
  source_id: string;
  observed_at: string;
  payload: Record<string, unknown>;
}

export interface ProposalRef {
  proposal_id: string;
  status: string;
  expires_at: string;
  decision: { decision: string; approver_id: string; decided_at: string } | null;
  transfer: { status: string; request_id: string | null } | null;
}

export interface RunDetail extends RunSummary {
  findings: Finding[];
  proposals: ProposalRef[];
}

export interface RunListResponse {
  items: RunSummary[];
  next_cursor: string | null;
}

export interface ProposalPayload {
  schema_version: number;
  sku: string;
  source_store_id: string;
  target_store_id: string;
  quantity: number;
  source_inventory_version: number;
  target_inventory_version: number;
  policy_version: string;
}

export interface Proposal {
  proposal_id: string;
  run_id: string;
  proposer_id: string;
  payload: ProposalPayload;
  payload_hash: string;
  status: string;
  expires_at: string;
  stock: { source: StoreStock; target: StoreStock; sales_until: string } | null;
}

export interface DecisionRecord {
  proposal_id: string;
  decision: string;
  payload_hash: string;
  approver_id: string;
  decided_at: string;
  run_id: string;
  dispatch_generation: number | null;
}

export interface DocumentMeta {
  document_id: string;
  policy_key: string;
  title: string;
  language: string;
  revision: number;
  status: string;
  regions: string[];
  roles: string[];
  chunk_count: number;
}

export interface EvaluationGate {
  name: string;
  threshold: number;
  actual: number | null;
  status: string;
}

export interface EvaluationReport {
  report_date: string | null;
  measurement_kind: string | null;
  gates: EvaluationGate[];
  live: { status: string; reason?: string };
  baseline: Record<string, unknown>;
  load: Record<string, unknown> | null;
  restore_drill: Record<string, unknown> | null;
  latency_ms: Record<string, unknown>;
  case_count: number | null;
}

export function getHealth(kind: "live" | "ready"): Promise<HealthStatus> {
  return request<HealthStatus>(`/health/${kind}`);
}

export function login(userId: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/token", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, password }),
  });
}

export function listStores(): Promise<Store[]> {
  return request<Store[]>("/stores");
}

export function listRuns(): Promise<RunListResponse> {
  return request<RunListResponse>("/runs?limit=50");
}

export function getRun(runId: string): Promise<RunDetail> {
  return request<RunDetail>(`/runs/${runId}`);
}

export function getRunEvidence(runId: string): Promise<{ items: EvidenceRecord[] }> {
  return request<{ items: EvidenceRecord[] }>(`/runs/${runId}/evidence`);
}

export function createRun(payload: {
  request_text: string;
  client_idempotency_key: string;
  store_filter?: string[];
}): Promise<RunSummary> {
  return request<RunSummary>("/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelRun(runId: string): Promise<RunSummary> {
  return request<RunSummary>(`/runs/${runId}/cancel`, { method: "POST" });
}

export function listApprovals(pending = true): Promise<Proposal[]> {
  return request<Proposal[]>(`/approvals?pending=${pending}`);
}

export function decideApproval(
  proposalId: string,
  decision: "APPROVED" | "REJECTED",
  payloadHash: string,
): Promise<DecisionRecord> {
  return request<DecisionRecord>(`/approvals/${proposalId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision, payload_hash: payloadHash }),
  });
}

export function listDocuments(): Promise<DocumentMeta[]> {
  return request<DocumentMeta[]>("/documents");
}

export function getEvaluations(): Promise<EvaluationReport> {
  return request<EvaluationReport>("/evaluations");
}
