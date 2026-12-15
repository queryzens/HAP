const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
const TOKEN_KEY = "hap_access_token";
let memoryToken: string | null = null;

export function getStoredToken(): string | null {
  try {
    return globalThis.localStorage?.getItem(TOKEN_KEY) ?? memoryToken;
  } catch {
    return memoryToken;
  }
}

export function setStoredToken(token: string | null): void {
  memoryToken = token;
  try {
    if (token) {
      globalThis.localStorage?.setItem(TOKEN_KEY, token);
    } else {
      globalThis.localStorage?.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignore storage errors in restricted environments
  }
}

export class UnauthorizedError extends Error {}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { ...headers, ...(options?.headers as Record<string, string> | undefined) },
  });
  if (res.status === 401) {
    throw new UnauthorizedError("Authentication required");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export interface OverviewReport {
  active_requisitions: number;
  active_applications: number;
  active_sla_timers: number;
  breached_sla_timers: number;
  completed_sla_timers: number;
  sla_compliance_rate: number;
  notifications_attempted: number;
  notifications_delivered: number;
  notifications_replied: number;
  pending_appeals: number;
  requisition_bottlenecks: {
    requisition_id: string;
    title: string;
    active_applications: number;
    breached_slas: number;
  }[];
}

export interface Requisition {
  id: string;
  external_id: string;
  title: string;
  department: string | null;
  status: string;
}

export interface Application {
  id: string;
  external_id: string;
  candidate_id: string;
  requisition_id: string;
  current_stage: string;
  status: string;
  awaiting_party: string;
  last_activity_at: string;
}

export interface Stakeholder {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "recruiter" | "hiring_manager" | "interviewer";
  is_active: boolean;
}

export interface SLAPolicy {
  id: string;
  name: string;
  activity_type: string;
  duration_minutes: number;
  business_days_only: boolean;
  pause_on_candidate_wait: boolean;
  is_active: boolean;
}

export interface SLATimer {
  id: string;
  policy_id: string;
  entity_type: string;
  entity_id: string;
  responsible_stakeholder_id: string | null;
  status: string;
  started_at: string;
  due_at: string;
  breached_at: string | null;
}

export interface AccountabilityEntry {
  id: string;
  subject_group: string;
  subject_id: string;
  incident_key: string;
  points_delta: number;
  evidence: Record<string, unknown>;
  is_reversed: boolean;
  created_at: string;
}

export interface NotificationLog {
  id: string;
  recipient_type: string;
  recipient_email: string;
  template_key: string;
  subject: string;
  status: string;
  attempted_at: string | null;
  delivered_at: string | null;
  replied_at: string | null;
}

export interface IntegrationConfig {
  id: string;
  provider: string;
  name: string;
  is_active: boolean;
  has_webhook_secret: boolean;
  last_synced_at: string | null;
}

export interface Appeal {
  id: string;
  entry_id: string;
  submitted_by_id: string | null;
  reason: string;
  status: "pending" | "approved" | "rejected";
  resolution_note: string | null;
  created_at: string;
}

export interface Holiday {
  id: string;
  holiday_date: string;
  name: string;
  region: string;
}

export interface AuditLog {
  id: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  created_at: string;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; stakeholder: Stakeholder }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  bootstrapAdmin: (email: string, full_name: string, password: string) =>
    request<{ access_token: string; stakeholder: Stakeholder }>("/api/v1/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password }),
    }),
  getOverview: () => request<OverviewReport>("/api/v1/reports/overview"),
  getRequisitions: () => request<Requisition[]>("/api/v1/requisitions"),
  getApplications: () => request<Application[]>("/api/v1/applications"),
  getStakeholders: () => request<Stakeholder[]>("/api/v1/stakeholders"),
  createStakeholder: (body: {
    email: string;
    full_name: string;
    role: string;
    password?: string;
  }) =>
    request<Stakeholder>("/api/v1/stakeholders", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateStakeholder: (id: string, body: { role?: string; is_active?: boolean }) =>
    request<Stakeholder>(`/api/v1/stakeholders/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  getSLAPolicies: () => request<SLAPolicy[]>("/api/v1/sla-policies"),
  createSLAPolicy: (body: Omit<SLAPolicy, "id" | "is_active" | "pause_on_candidate_wait">) =>
    request<SLAPolicy>("/api/v1/sla-policies", { method: "POST", body: JSON.stringify(body) }),
  getSLATimers: (statusFilter?: string) =>
    request<SLATimer[]>(
      statusFilter ? `/api/v1/sla-timers?status_filter=${statusFilter}` : "/api/v1/sla-timers"
    ),
  triggerSweep: () => request("/api/v1/sla-timers/sweep", { method: "POST" }),
  getAccountabilityEntries: (group?: string) =>
    request<AccountabilityEntry[]>(
      group ? `/api/v1/accountability/entries?subject_group=${group}` : "/api/v1/accountability/entries"
    ),
  getAppeals: () => request<Appeal[]>("/api/v1/accountability/appeals"),
  submitAppeal: (entry_id: string, reason: string) =>
    request<Appeal>("/api/v1/accountability/appeals", {
      method: "POST",
      body: JSON.stringify({ entry_id, reason }),
    }),
  resolveAppeal: (appeal_id: string, decision: "approved" | "rejected", resolution_note: string) =>
    request<Appeal>(`/api/v1/accountability/appeals/${appeal_id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ decision, resolution_note }),
    }),
  getNotifications: () => request<NotificationLog[]>("/api/v1/notifications"),
  getIntegrations: () => request<IntegrationConfig[]>("/api/v1/integrations/configs"),
  createIntegration: (body: { provider: string; name: string; webhook_secret?: string }) =>
    request<IntegrationConfig>("/api/v1/integrations/configs", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  toggleIntegration: (id: string, is_active: boolean) =>
    request<IntegrationConfig>(`/api/v1/integrations/configs/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),
  getHolidays: () => request<Holiday[]>("/api/v1/holidays"),
  createHoliday: (body: { holiday_date: string; name: string; region: string }) =>
    request<Holiday>("/api/v1/holidays", { method: "POST", body: JSON.stringify(body) }),
  deleteHoliday: (id: string) =>
    request<void>(`/api/v1/holidays/${id}`, { method: "DELETE" }),
  getAuditLogs: () => request<AuditLog[]>("/api/v1/audit-logs?limit=50"),
};
