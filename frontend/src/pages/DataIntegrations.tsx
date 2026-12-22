import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Plug, RefreshCw, ShieldAlert, Zap } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  type ConnectorSpec,
  type IntegrationConnection,
  type SyncJob,
  createConnection,
  getConnections,
  getConnectors,
  getIntegrationsHealth,
  getSyncJobs,
  syncConnection,
  testConnection,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function DataIntegrations() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [tab, setTab] = useState<"connections" | "discover" | "history">("connections");
  const [connectors, setConnectors] = useState<ConnectorSpec[]>([]);
  const [connections, setConnections] = useState<IntegrationConnection[]>([]);
  const [jobs, setJobs] = useState<SyncJob[]>([]);
  const [health, setHealth] = useState<any>(null);
  const [selected, setSelected] = useState<ConnectorSpec | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [credFields, setCredFields] = useState<Record<string, string>>({});
  const [schedule, setSchedule] = useState("60");
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<{ type: "ok" | "error" | "warn"; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    setLoading(true);
    try {
      const [cSpecs, cList, jList, h] = await Promise.all([
        getConnectors(businessId),
        getConnections(businessId),
        getSyncJobs(businessId),
        getIntegrationsHealth(businessId),
      ]);
      setConnectors(cSpecs);
      setConnections(cList);
      setJobs(jList);
      setHealth(h);
    } catch {
      setMessage({ type: "error", text: "Failed to load integrations data from backend." });
    } finally {
      setLoading(false);
    }
  }, [businessId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleConnect(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId || !selected) return;
    try {
      await createConnection(businessId, {
        connector_key: selected.connector_key,
        display_name: displayName || selected.name,
        credentials: Object.keys(credFields).length ? credFields : undefined,
        field_mapping_json: selected.default_field_mapping,
        sync_schedule_minutes: schedule ? Number(schedule) : undefined,
      });
      setMessage({
        type: "ok",
        text: `Created '${displayName || selected.name}'. External connectors remain 'pending_auth' until verification succeeds.`,
      });
      setSelected(null);
      setDisplayName("");
      setCredFields({});
      setTab("connections");
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Could not create connection." });
    }
  }

  async function handleTest(conn: IntegrationConnection) {
    if (!businessId) return;
    try {
      const res = await testConnection(businessId, conn.id);
      setMessage({
        type: res.verified ? "ok" : "warn",
        text: res.verified ? `Connectivity verified for ${conn.display_name}.` : `Verification incomplete: ${res.error}`,
      });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Connectivity test failed." });
    }
  }

  async function handleSync(conn: IntegrationConnection) {
    if (!businessId) return;
    try {
      const job = await syncConnection(businessId, conn.id);
      setMessage({
        type: job.status === "succeeded" ? "ok" : "warn",
        text: `Sync job ${job.status}: ${job.error_message || "check Sync History for diagnostics."}`,
      });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Sync failed." });
    }
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 1 · DATA PIPELINE</div>
          <h1>POS &amp; Business Data Integrations</h1>
          <p>
            Connect POS systems, e-commerce, accounting, suppliers, webhooks, or manual CSV/Excel imports.
            Credentials are sealed server-side and connections are never shown as connected before verification.
          </p>
        </div>
        <div className="v2-actions">
          <button className="v2-btn" onClick={loadAll}>
            <RefreshCw size={14} /> Refresh
          </button>
          <button className="v2-btn v2-btn-primary" onClick={() => setTab("discover")}>
            <Plug size={14} /> Add Integration
          </button>
        </div>
      </div>

      {message && (
        <div className={`v2-banner ${message.type}`}>
          <span>{message.text}</span>
        </div>
      )}

      {health && (
        <div className="v2-kpi-grid">
          <div className="v2-kpi"><div className="v2-kpi-label">Configured</div><div className="v2-kpi-value">{health.counts.total}</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Verified Connected</div><div className="v2-kpi-value">{health.counts.connected}</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Pending Auth</div><div className="v2-kpi-value">{health.counts.pending_auth}</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Errors</div><div className="v2-kpi-value">{health.counts.error}</div></div>
          <div className="v2-kpi">
            <div className="v2-kpi-label">CSV/Excel Fallback</div>
            <div className="v2-kpi-value" style={{ fontSize: 16, color: "#6ce0ad" }}>Ready</div>
          </div>
        </div>
      )}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "connections" ? "active" : ""}`} onClick={() => setTab("connections")}>
          Active Connections ({connections.length})
        </button>
        <button className={`v2-tab ${tab === "discover" ? "active" : ""}`} onClick={() => setTab("discover")}>
          Connector Registry ({connectors.length})
        </button>
        <button className={`v2-tab ${tab === "history" ? "active" : ""}`} onClick={() => setTab("history")}>
          Sync History ({jobs.length})
        </button>
      </div>

      {loading ? (
        <div className="v2-empty">Loading integration registry...</div>
      ) : tab === "connections" ? (
        connections.length === 0 ? (
          <div className="v2-empty">
            No integrations configured yet. Use the Connector Registry tab to connect a POS, webhook, REST API, or keep using CSV/Excel Data Imports.
          </div>
        ) : (
          <div className="v2-list">
            {connections.map((conn) => (
              <div key={conn.id} className="v2-list-item">
                <div className="v2-row-between">
                  <div>
                    <strong style={{ fontSize: 14 }}>{conn.display_name}</strong>{" "}
                    <span className={`v2-badge ${conn.status}`}>{conn.status.replace("_", " ")}</span>{" "}
                    {conn.is_commercial && <span className="v2-badge info">Optional Commercial</span>}
                    <div style={{ fontSize: 11, color: "#8892a6", marginTop: 4 }}>
                      {conn.connector_name} · Auth: {conn.auth_type} · Hint: {conn.credential_hint || "none"} ·
                      Schedule: {conn.sync_schedule_minutes ? `every ${conn.sync_schedule_minutes}m` : "manual"}
                    </div>
                  </div>
                  <div className="v2-actions">
                    <button className="v2-btn" onClick={() => handleTest(conn)}>
                      <CheckCircle2 size={14} /> Test Connectivity
                    </button>
                    <button className="v2-btn v2-btn-primary" onClick={() => handleSync(conn)}>
                      <Zap size={14} /> Sync Now
                    </button>
                  </div>
                </div>
                {conn.last_error && (
                  <div className="v2-banner warn" style={{ marginTop: 10 }}>
                    <ShieldAlert size={15} /> {conn.last_error}
                  </div>
                )}
              </div>
            ))}
          </div>
        )
      ) : tab === "discover" ? (
        <div className="v2-grid-2">
          <div className="v2-grid-3" style={{ gridColumn: selected ? "span 1" : "span 2" }}>
            {connectors.map((spec) => (
              <div key={spec.connector_key} className="v2-card" style={{ cursor: "pointer", borderColor: selected?.connector_key === spec.connector_key ? "#f58235" : undefined }} onClick={() => { setSelected(spec); setDisplayName(spec.name); setCredFields({}); }}>
                <div className="v2-row-between">
                  <strong style={{ fontSize: 13 }}>{spec.name}</strong>
                  <span className="v2-badge info">{spec.category}</span>
                </div>
                <p style={{ fontSize: 11.5, color: "#8a94a8", margin: "8px 0" }}>{spec.description}</p>
                <div style={{ fontSize: 10, color: "#738096" }}>
                  {spec.is_commercial ? "Optional commercial API · " : "Free / Open · "}
                  Auth: {spec.auth_type}
                </div>
              </div>
            ))}
          </div>
          {selected && (
            <form className="v2-card" onSubmit={handleConnect}>
              <h3 className="v2-card-title">Configure {selected.name}</h3>
              <p className="v2-card-sub">{selected.setup_docs}</p>
              <div className="v2-list">
                <div className="v2-field">
                  <label>Connection Display Name</label>
                  <input className="v2-input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} required />
                </div>
                {selected.required_fields.map((field) => (
                  <div className="v2-field" key={field}>
                    <label>{field}</label>
                    <input
                      className="v2-input"
                      type={field.includes("secret") || field.includes("token") || field.includes("key") ? "password" : "text"}
                      value={credFields[field] || ""}
                      onChange={(e) => setCredFields((prev) => ({ ...prev, [field]: e.target.value }))}
                      placeholder={`Enter ${field}`}
                    />
                  </div>
                ))}
                <div className="v2-field">
                  <label>Sync Schedule (minutes, optional)</label>
                  <input className="v2-input" type="number" min={5} max={10080} value={schedule} onChange={(e) => setSchedule(e.target.value)} />
                </div>
                <div className="v2-actions">
                  <button type="submit" className="v2-btn v2-btn-primary">Save Connection</button>
                  <button type="button" className="v2-btn" onClick={() => setSelected(null)}>Cancel</button>
                </div>
              </div>
            </form>
          )}
        </div>
      ) : (
        <div className="v2-card">
          <h3 className="v2-card-title">Synchronization &amp; Diagnostics History</h3>
          {jobs.length === 0 ? (
            <div className="v2-empty">No sync jobs executed yet.</div>
          ) : (
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead>
                  <tr><th>Type</th><th>Status</th><th>Received</th><th>Imported</th><th>Duplicates</th><th>Failed</th><th>Note / Error</th><th>Time</th></tr>
                </thead>
                <tbody>
                  {jobs.map((j) => (
                    <tr key={j.id}>
                      <td>{j.job_type}</td>
                      <td><span className={`v2-badge ${j.status}`}>{j.status}</span></td>
                      <td>{j.records_received}</td>
                      <td>{j.records_imported}</td>
                      <td>{j.records_skipped_duplicate}</td>
                      <td>{j.records_failed}</td>
                      <td>{j.error_message || "OK"}</td>
                      <td>{new Date(j.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
