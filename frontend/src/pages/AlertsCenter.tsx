import { useCallback, useEffect, useState } from "react";
import { Bell, Check, CheckCheck, RefreshCw, Sliders } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  evaluateAlerts,
  getAlertPreferences,
  getAlertRules,
  getAlerts,
  saveAlertPreferences,
  updateAlertRule,
  updateAlertStatus,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function AlertsCenter({ onCountChange }: { onCountChange?: (openCount: number) => void }) {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [tab, setTab] = useState<"alerts" | "rules" | "prefs">("alerts");
  const [alerts, setAlerts] = useState<any[]>([]);
  const [rules, setRules] = useState<any[]>([]);
  const [prefs, setPrefs] = useState<any>({ in_app_enabled: true, email_enabled: false, email_address: "", min_severity: "low" });
  const [statusFilter, setStatusFilter] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function perform(action: () => Promise<void>) {
    setError("");
    try { await action(); } catch { setError("The alert request failed. Check your permissions and try again."); }
  }

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
    const [a, r, p] = await Promise.all([
      getAlerts(businessId, statusFilter ? { status: statusFilter } : {}),
      getAlertRules(businessId),
      getAlertPreferences(businessId),
    ]);
    setAlerts(a.alerts);
    onCountChange?.(a.open_count);
    setRules(r);
    setPrefs(p);
    } catch { setError("Unable to load alert settings or notifications."); }
  }, [businessId, statusFilter, onCountChange]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleEvaluate() {
    if (!businessId) return;
    const res = await evaluateAlerts(businessId);
    setMessage(`Evaluated ${res.checks_executed} categories: ${res.alerts_created} new, ${res.alerts_updated} deduplicated/updated.`);
    await loadAll();
  }

  async function handleAction(id: string, status: string) {
    if (!businessId) return;
    await updateAlertStatus(businessId, id, status);
    await loadAll();
  }

  async function handleToggleRule(rule: any) {
    if (!businessId) return;
    await updateAlertRule(businessId, rule.rule_key, { enabled: !rule.enabled });
    await loadAll();
  }

  async function handleSavePrefs(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId) return;
    await saveAlertPreferences(businessId, prefs);
    setMessage("Notification preferences saved.");
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 6 · SMART NOTIFICATIONS</div>
          <h1>Notifications &amp; Intelligent Alerts</h1>
          <p>
            Deduplicated threshold alerts across sales, margins, inventory, expiry, suppliers, competitors, customer churn, integrations, and data quality.
          </p>
        </div>
        <div className="v2-actions">
          <button className="v2-btn" onClick={loadAll}><RefreshCw size={14} /> Refresh</button>
          <button className="v2-btn v2-btn-primary" onClick={() => perform(handleEvaluate)}><Bell size={14} /> Evaluate Rules Now</button>
        </div>
      </div>

      {message && <div className="v2-banner ok">{message}</div>}
      {error && <div className="v2-banner error" role="alert">{error}</div>}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "alerts" ? "active" : ""}`} onClick={() => setTab("alerts")}>Alert Feed ({alerts.length})</button>
        <button className={`v2-tab ${tab === "rules" ? "active" : ""}`} onClick={() => setTab("rules")}><Sliders size={12} /> Rules &amp; Thresholds ({rules.length})</button>
        <button className={`v2-tab ${tab === "prefs" ? "active" : ""}`} onClick={() => setTab("prefs")}>Preferences</button>
      </div>

      {tab === "alerts" ? (
        <>
          <div className="v2-actions">
            {["", "open", "acknowledged", "resolved", "dismissed"].map((s) => (
              <button key={s} className={`v2-btn ${statusFilter === s ? "v2-btn-primary" : ""}`} onClick={() => setStatusFilter(s)}>
                {s || "All"}
              </button>
            ))}
          </div>
          {alerts.length === 0 ? (
            <div className="v2-empty">No alerts match the current filter. Click "Evaluate Rules Now" to scan business data.</div>
          ) : (
            <div className="v2-list">
              {alerts.map((a) => (
                <div key={a.id} className="v2-list-item">
                  <div className="v2-row-between">
                    <div>
                      <span className={`v2-badge ${a.severity}`}>{a.severity}</span>{" "}
                      <span className={`v2-badge ${a.status}`}>{a.status}</span>{" "}
                      <strong style={{ fontSize: 13.5, marginLeft: 4 }}>{a.title}</strong>
                      <div style={{ fontSize: 11.5, color: "#9aa5b8", marginTop: 6 }}>{a.summary}</div>
                      {a.recommended_action && (
                        <div style={{ fontSize: 11, color: "#f5a56c", marginTop: 4 }}>Action: {a.recommended_action}</div>
                      )}
                      <div style={{ fontSize: 10, color: "#6f7b90", marginTop: 5 }}>
                        Category: {a.category} · Seen {a.occurrence_count}× · Last seen: {new Date(a.last_seen_at).toLocaleString()}
                      </div>
                    </div>
                    <div className="v2-actions">
                      {a.status === "open" && <button className="v2-btn" onClick={() => perform(() => handleAction(a.id, "acknowledged"))}><Check size={13} /> Ack</button>}
                      {a.status !== "resolved" && <button className="v2-btn v2-btn-success" onClick={() => perform(() => handleAction(a.id, "resolved"))}><CheckCheck size={13} /> Resolve</button>}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      ) : tab === "rules" ? (
        <div className="v2-card">
          <div className="v2-table-wrap">
            <table className="v2-table">
              <thead><tr><th>Rule</th><th>Category</th><th>Severity</th><th>Threshold</th><th>Status</th><th>Toggle</th></tr></thead>
              <tbody>
                {rules.map((r) => (
                  <tr key={r.rule_key}>
                    <td><strong>{r.name}</strong><div style={{ fontSize: 10.5, color: "#7f8aa0" }}>{r.description}</div></td>
                    <td>{r.category}</td>
                    <td><span className={`v2-badge ${r.severity}`}>{r.severity}</span></td>
                    <td>{r.threshold_value} {r.threshold_unit}</td>
                    <td><span className={`v2-badge ${r.enabled ? "ok" : "paused"}`}>{r.enabled ? "enabled" : "disabled"}</span></td>
                    <td><button className="v2-btn" onClick={() => perform(() => handleToggleRule(r))}>{r.enabled ? "Disable" : "Enable"}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <form className="v2-card" onSubmit={e => { e.preventDefault(); void perform(() => handleSavePrefs(e)); }} style={{ maxWidth: 520 }}>
          <h3 className="v2-card-title">My Alert Preferences</h3>
          <div className="v2-list">
            <label style={{ display: "flex", gap: 8, fontSize: 12 }}><input type="checkbox" checked={prefs.in_app_enabled} onChange={(e) => setPrefs({ ...prefs, in_app_enabled: e.target.checked })} /> Enable in-app notifications</label>
            <label style={{ display: "flex", gap: 8, fontSize: 12 }}><input type="checkbox" checked={prefs.email_enabled} onChange={(e) => setPrefs({ ...prefs, email_enabled: e.target.checked })} /> Enable optional email alerts (requires SMTP env config)</label>
            <div className="v2-field"><label>Email Address</label><input className="v2-input" value={prefs.email_address || ""} onChange={(e) => setPrefs({ ...prefs, email_address: e.target.value })} /></div>
            <div className="v2-field">
              <label>Minimum Severity</label>
              <select className="v2-select" value={prefs.min_severity} onChange={(e) => setPrefs({ ...prefs, min_severity: e.target.value })}>
                {["critical", "high", "medium", "low", "info"].map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <button className="v2-btn v2-btn-primary" type="submit">Save Preferences</button>
          </div>
        </form>
      )}
    </div>
  );
}
