import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AccountabilityEntry,
  Application,
  AuditLog,
  IntegrationConfig,
  NotificationLog,
  OverviewReport,
  Requisition,
  SLAPolicy,
  SLATimer,
  Stakeholder,
  UnauthorizedError,
  api,
  setStoredToken,
} from "./api";

type SectionId =
  | "overview"
  | "pipelines"
  | "violations"
  | "recruiters"
  | "interviewers"
  | "communications"
  | "reports"
  | "integrations"
  | "sla_policies"
  | "audit_logs";

const NAV_ITEMS: { id: SectionId; label: string }[] = [
  { id: "overview", label: "1. Overview" },
  { id: "pipelines", label: "2. Active Pipelines" },
  { id: "violations", label: "3. SLA Violations" },
  { id: "recruiters", label: "4. Recruiter Accountability" },
  { id: "interviewers", label: "5. Interviewer Accountability" },
  { id: "communications", label: "6. Candidate Communications" },
  { id: "reports", label: "7. Reports & Analytics" },
  { id: "integrations", label: "8. Integrations" },
  { id: "sla_policies", label: "9. SLA Policies" },
  { id: "audit_logs", label: "10. Audit Logs" },
];

export function App() {
  const [section, setSection] = useState<SectionId>("overview");
  const [error, setError] = useState<string | null>(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  const [overview, setOverview] = useState<OverviewReport | null>(null);
  const [requisitions, setRequisitions] = useState<Requisition[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [stakeholders, setStakeholders] = useState<Stakeholder[]>([]);
  const [slaTimers, setSlaTimers] = useState<SLATimer[]>([]);
  const [slaPolicies, setSlaPolicies] = useState<SLAPolicy[]>([]);
  const [recruiterEntries, setRecruiterEntries] = useState<AccountabilityEntry[]>([]);
  const [interviewerEntries, setInterviewerEntries] = useState<AccountabilityEntry[]>([]);
  const [notifications, setNotifications] = useState<NotificationLog[]>([]);
  const [integrations, setIntegrations] = useState<IntegrationConfig[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);

  const [policyName, setPolicyName] = useState("");
  const [policyActivity, setPolicyActivity] = useState("interview_feedback");
  const [policyMinutes, setPolicyMinutes] = useState(2880);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [ov, reqs, apps, stks, timers, policies, recEnt, intEnt, notifs, ints, audits] =
        await Promise.all([
          api.getOverview(),
          api.getRequisitions(),
          api.getApplications(),
          api.getStakeholders(),
          api.getSLATimers(),
          api.getSLAPolicies(),
          api.getAccountabilityEntries("recruiter"),
          api.getAccountabilityEntries("interviewer"),
          api.getNotifications(),
          api.getIntegrations(),
          api.getAuditLogs(),
        ]);
      setOverview(ov);
      setRequisitions(reqs);
      setApplications(apps);
      setStakeholders(stks);
      setSlaTimers(timers);
      setSlaPolicies(policies);
      setRecruiterEntries(recEnt);
      setInterviewerEntries(intEnt);
      setNotifications(notifs);
      setIntegrations(ints);
      setAuditLogs(audits);
      setAuthRequired(false);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthRequired(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load dashboard data");
      }
    }
  }, []);

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.login(loginEmail, loginPassword);
      setStoredToken(res.access_token);
      setAuthRequired(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setAuthRequired(true);
  }

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreatePolicy(e: FormEvent) {
    e.preventDefault();
    if (!policyName.trim()) return;
    try {
      await api.createSLAPolicy({
        name: policyName.trim(),
        activity_type: policyActivity,
        duration_minutes: Number(policyMinutes),
        business_days_only: policyActivity !== "interview_feedback",
      });
      setPolicyName("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create SLA policy");
    }
  }

  async function handleRunSweep() {
    try {
      await api.triggerSweep();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run SLA sweep");
    }
  }

  const breachedTimers = slaTimers.filter((t) => t.status === "breached");

  if (authRequired) {
    return (
      <div style={{ maxWidth: 380, margin: "80px auto", padding: 24 }} className="card">
        <h2 style={{ marginTop: 0 }}>HAP Sign In</h2>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={(e) => void handleLogin(e)} style={{ display: "grid", gap: 12 }}>
          <input
            type="email"
            placeholder="Email"
            value={loginEmail}
            onChange={(e) => setLoginEmail(e.target.value)}
            required
          />
          <input
            type="password"
            placeholder="Password"
            value={loginPassword}
            onChange={(e) => setLoginPassword(e.target.value)}
            required
          />
          <button type="submit" className="btn">
            Sign In
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          HAP Dashboard
          <small>Hiring Accountability Platform</small>
        </div>
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`nav-btn ${section === item.id ? "active" : ""}`}
            onClick={() => setSection(item.id)}
          >
            {item.label}
          </button>
        ))}
        <button
          type="button"
          className="nav-btn"
          style={{ marginTop: "auto" }}
          onClick={handleLogout}
        >
          Sign Out
        </button>
      </aside>

      <main className="main">
        <div className="header">
          <h1>{NAV_ITEMS.find((n) => n.id === section)?.label}</h1>
          <div style={{ display: "flex", gap: "8px" }}>
            <button type="button" className="btn" onClick={() => void handleRunSweep()}>
              Run SLA Sweep
            </button>
            <button type="button" className="btn" onClick={() => void loadData()}>
              Refresh
            </button>
          </div>
        </div>

        {error && <div className="error-banner">{error}</div>}

        {section === "overview" && (
          <>
            <div className="grid">
              <div className="card">
                <div className="card-label">SLA Compliance</div>
                <div className="card-value">{overview?.sla_compliance_rate ?? 100}%</div>
              </div>
              <div className="card">
                <div className="card-label">Active Requisitions</div>
                <div className="card-value">{overview?.active_requisitions ?? 0}</div>
              </div>
              <div className="card">
                <div className="card-label">Active Applications</div>
                <div className="card-value">{overview?.active_applications ?? 0}</div>
              </div>
              <div className="card">
                <div className="card-label">Breached SLAs</div>
                <div className="card-value">{overview?.breached_sla_timers ?? 0}</div>
              </div>
              <div className="card">
                <div className="card-label">Pending Appeals</div>
                <div className="card-value">{overview?.pending_appeals ?? 0}</div>
              </div>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Open Requisition</th>
                  <th>Active Applications</th>
                  <th>Breached SLAs</th>
                </tr>
              </thead>
              <tbody>
                {(overview?.requisition_bottlenecks ?? []).map((b) => (
                  <tr key={b.requisition_id}>
                    <td>{b.title}</td>
                    <td>{b.active_applications}</td>
                    <td>{b.breached_slas}</td>
                  </tr>
                ))}
                {(overview?.requisition_bottlenecks ?? []).length === 0 && (
                  <tr>
                    <td colSpan={3}>No open requisitions yet.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </>
        )}

        {section === "pipelines" && (
          <table>
            <thead>
              <tr>
                <th>Application</th>
                <th>Stage</th>
                <th>Status</th>
                <th>Awaiting Party</th>
                <th>Last Activity</th>
              </tr>
            </thead>
            <tbody>
              {applications.map((app) => (
                <tr key={app.id}>
                  <td>{app.external_id}</td>
                  <td>{app.current_stage}</td>
                  <td>
                    <span className="badge ok">{app.status}</span>
                  </td>
                  <td>{app.awaiting_party}</td>
                  <td>{new Date(app.last_activity_at).toLocaleString()}</td>
                </tr>
              ))}
              {applications.length === 0 && (
                <tr>
                  <td colSpan={5}>No applications tracked yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "violations" && (
          <table>
            <thead>
              <tr>
                <th>Timer ID</th>
                <th>Entity Type</th>
                <th>Status</th>
                <th>Due At</th>
                <th>Breached At</th>
              </tr>
            </thead>
            <tbody>
              {breachedTimers.map((t) => (
                <tr key={t.id}>
                  <td>{t.id.slice(0, 8)}</td>
                  <td>{t.entity_type}</td>
                  <td>
                    <span className="badge danger">{t.status}</span>
                  </td>
                  <td>{new Date(t.due_at).toLocaleString()}</td>
                  <td>{t.breached_at ? new Date(t.breached_at).toLocaleString() : "-"}</td>
                </tr>
              ))}
              {breachedTimers.length === 0 && (
                <tr>
                  <td colSpan={5}>No SLA violations recorded.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "recruiters" && (
          <table>
            <thead>
              <tr>
                <th>Recruiter</th>
                <th>Incident</th>
                <th>Points</th>
                <th>Reversed</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {recruiterEntries.map((e) => (
                <tr key={e.id}>
                  <td>
                    {stakeholders.find((s) => s.id === e.subject_id)?.full_name ?? e.subject_id}
                  </td>
                  <td>{e.incident_key}</td>
                  <td>{e.points_delta}</td>
                  <td>{e.is_reversed ? "Yes" : "No"}</td>
                  <td>{new Date(e.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {recruiterEntries.length === 0 && (
                <tr>
                  <td colSpan={5}>No recruiter accountability entries yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "interviewers" && (
          <table>
            <thead>
              <tr>
                <th>Interviewer</th>
                <th>Incident</th>
                <th>Points</th>
                <th>Reversed</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {interviewerEntries.map((e) => (
                <tr key={e.id}>
                  <td>
                    {stakeholders.find((s) => s.id === e.subject_id)?.full_name ?? e.subject_id}
                  </td>
                  <td>{e.incident_key}</td>
                  <td>{e.points_delta}</td>
                  <td>{e.is_reversed ? "Yes" : "No"}</td>
                  <td>{new Date(e.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {interviewerEntries.length === 0 && (
                <tr>
                  <td colSpan={5}>No interviewer accountability entries yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "communications" && (
          <table>
            <thead>
              <tr>
                <th>Recipient</th>
                <th>Template</th>
                <th>Status</th>
                <th>Attempted</th>
                <th>Delivered</th>
                <th>Replied</th>
              </tr>
            </thead>
            <tbody>
              {notifications.map((n) => (
                <tr key={n.id}>
                  <td>{n.recipient_email}</td>
                  <td>{n.template_key}</td>
                  <td>
                    <span className="badge">{n.status}</span>
                  </td>
                  <td>{n.attempted_at ? new Date(n.attempted_at).toLocaleString() : "-"}</td>
                  <td>{n.delivered_at ? new Date(n.delivered_at).toLocaleString() : "-"}</td>
                  <td>{n.replied_at ? new Date(n.replied_at).toLocaleString() : "-"}</td>
                </tr>
              ))}
              {notifications.length === 0 && (
                <tr>
                  <td colSpan={6}>No notifications sent yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "reports" && (
          <div className="grid">
            <div className="card">
              <div className="card-label">Completed SLAs</div>
              <div className="card-value">{overview?.completed_sla_timers ?? 0}</div>
            </div>
            <div className="card">
              <div className="card-label">Emails Attempted</div>
              <div className="card-value">{overview?.notifications_attempted ?? 0}</div>
            </div>
            <div className="card">
              <div className="card-label">Emails Delivered</div>
              <div className="card-value">{overview?.notifications_delivered ?? 0}</div>
            </div>
            <div className="card">
              <div className="card-label">Candidate Replies</div>
              <div className="card-value">{overview?.notifications_replied ?? 0}</div>
            </div>
            <div className="card">
              <div className="card-label">Total Requisitions</div>
              <div className="card-value">{requisitions.length}</div>
            </div>
          </div>
        )}

        {section === "integrations" && (
          <table>
            <thead>
              <tr>
                <th>Provider</th>
                <th>Name</th>
                <th>Active</th>
                <th>Secret Configured</th>
                <th>Last Synced</th>
              </tr>
            </thead>
            <tbody>
              {integrations.map((i) => (
                <tr key={i.id}>
                  <td>{i.provider}</td>
                  <td>{i.name}</td>
                  <td>{i.is_active ? "Yes" : "No"}</td>
                  <td>{i.has_webhook_secret ? "Yes" : "No"}</td>
                  <td>{i.last_synced_at ? new Date(i.last_synced_at).toLocaleString() : "-"}</td>
                </tr>
              ))}
              {integrations.length === 0 && (
                <tr>
                  <td colSpan={5}>No integrations configured yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}

        {section === "sla_policies" && (
          <>
            <form className="form-row" onSubmit={(e) => void handleCreatePolicy(e)}>
              <input
                type="text"
                placeholder="Policy name (e.g. Feedback 48h)"
                value={policyName}
                onChange={(e) => setPolicyName(e.target.value)}
                required
              />
              <select
                value={policyActivity}
                onChange={(e) => setPolicyActivity(e.target.value)}
              >
                <option value="interview_feedback">Interview Feedback</option>
                <option value="candidate_status_update">Candidate Status Update</option>
                <option value="decision_communication">Decision Communication</option>
                <option value="cancellation_notice">Cancellation Notice</option>
              </select>
              <input
                type="number"
                min={1}
                value={policyMinutes}
                onChange={(e) => setPolicyMinutes(Number(e.target.value))}
              />
              <button type="submit" className="btn">
                Add SLA Policy
              </button>
            </form>

            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Activity</th>
                  <th>Duration (mins)</th>
                  <th>Business Days Only</th>
                  <th>Active</th>
                </tr>
              </thead>
              <tbody>
                {slaPolicies.map((p) => (
                  <tr key={p.id}>
                    <td>{p.name}</td>
                    <td>{p.activity_type}</td>
                    <td>{p.duration_minutes}</td>
                    <td>{p.business_days_only ? "Yes" : "No"}</td>
                    <td>{p.is_active ? "Yes" : "No"}</td>
                  </tr>
                ))}
                {slaPolicies.length === 0 && (
                  <tr>
                    <td colSpan={5}>No SLA policies configured yet.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </>
        )}

        {section === "audit_logs" && (
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Entity</th>
                <th>Entity ID</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log) => (
                <tr key={log.id}>
                  <td>{new Date(log.created_at).toLocaleString()}</td>
                  <td>{log.action}</td>
                  <td>{log.actor_id ?? log.actor_type}</td>
                  <td>{log.entity_type}</td>
                  <td>{log.entity_id.slice(0, 8)}</td>
                </tr>
              ))}
              {auditLogs.length === 0 && (
                <tr>
                  <td colSpan={5}>No audit logs recorded yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </main>
    </div>
  );
}

export default App;
