import { useCallback, useEffect, useState } from "react";
import { Activity, FileText, Play, RefreshCw, Sparkles } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  generateBriefing,
  getBriefings,
  getMonitoringRuns,
  getMonitoringStatus,
  triggerMonitoringRun,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function BriefingsAndMonitoring() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [tab, setTab] = useState<"briefings" | "monitoring">("briefings");
  const [briefings, setBriefings] = useState<any[]>([]);
  const [status, setStatus] = useState<any>(null);
  const [runs, setRuns] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
    const [b, st, r] = await Promise.all([
      getBriefings(businessId),
      getMonitoringStatus(businessId),
      getMonitoringRuns(businessId),
    ]);
    setBriefings(b);
    setStatus(st);
    setRuns(r);
    setError("");
    } catch { setError("Unable to load briefings or monitoring status."); }
  }, [businessId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleGenerateBriefing() {
    if (!businessId) return;
    setBusy(true);
    try {
      await generateBriefing(businessId);
      setMessage("Fresh Intelligent Owner Briefing generated from verified business data.");
      await loadAll();
    } catch { setError("Unable to generate the briefing."); } finally {
      setBusy(false);
    }
  }

  async function handleRunMonitoring() {
    if (!businessId) return;
    setBusy(true);
    try {
      const res = await triggerMonitoringRun(businessId, true);
      setMessage(`Monitoring cycle completed: ${res.checks_executed} checks, ${res.alerts_created} new alert(s), ${res.alerts_updated} updated.`);
      await loadAll();
    } catch { setError("Monitoring scan failed."); } finally {
      setBusy(false);
    }
  }

  const latest = briefings[0];

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 10 · PROACTIVE INTELLIGENCE</div>
          <h1>Owner Briefings &amp; Continuous Monitoring</h1>
          <p>
            Automated daily executive briefings and backend monitoring independent of browser tabs.
            Explicitly displays when scheduled background monitoring is paused.
          </p>
        </div>
        <div className="v2-actions">
          <button className="v2-btn" onClick={loadAll}><RefreshCw size={14} /> Refresh</button>
          <button className="v2-btn" onClick={handleGenerateBriefing} disabled={busy}><FileText size={14} /> Generate Briefing</button>
          <button className="v2-btn v2-btn-primary" onClick={handleRunMonitoring} disabled={busy}><Play size={14} /> Run Monitoring Scan</button>
        </div>
      </div>

      {message && <div className="v2-banner ok">{message}</div>}
      {error && <div className="v2-banner error" role="alert">{error}</div>}

      {status && !status.running && (
        <div className="v2-banner warn">
          <Activity size={16} />
          <span>{status.paused_reason}</span>
        </div>
      )}
      {status?.running && !status.healthy && <div className="v2-banner warn">Scheduled worker is running with an unhealthy or pending cycle. {status.last_error}</div>}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "briefings" ? "active" : ""}`} onClick={() => setTab("briefings")}>Owner Briefings ({briefings.length})</button>
        <button className={`v2-tab ${tab === "monitoring" ? "active" : ""}`} onClick={() => setTab("monitoring")}>Monitoring Worker ({runs.length} runs)</button>
      </div>

      {tab === "briefings" ? (
        !latest ? (
          <div className="v2-empty">No owner briefings generated yet. Click "Generate Briefing" to build today's summary.</div>
        ) : (
          <>
            <div className="v2-card">
              <div className="v2-row-between">
                <div>
                  <span className="v2-badge ok"><Sparkles size={11} /> Latest Briefing · {latest.briefing_date}</span>
                  <h2 style={{ margin: "10px 0 4px", fontSize: 19 }}>{latest.headline}</h2>
                  <p style={{ margin: 0, fontSize: 11.5, color: "#8892a6" }}>
                    Historical snapshot · Generated {new Date(latest.generated_at).toLocaleString("en-IN", { timeZone: activeBusiness?.timezone })} · New alerts since previous visit: {latest.since_last_visit?.new_alerts_since ?? "No previous briefing"}
                  </p>
                </div>
              </div>
              <div className="v2-kpi-grid" style={{ marginTop: 16 }}>
                <div className="v2-kpi"><div className="v2-kpi-label">Yesterday Revenue</div><div className="v2-kpi-value">₹{Number(latest.summary.yesterday_revenue).toLocaleString("en-IN")}</div></div>
                <div className="v2-kpi"><div className="v2-kpi-label">7-Day Revenue</div><div className="v2-kpi-value">₹{Number(latest.summary.revenue_7d).toLocaleString("en-IN")}</div></div>
                <div className="v2-kpi"><div className="v2-kpi-label">Gross Margin</div><div className="v2-kpi-value">{latest.summary.gross_margin_pct != null ? `${latest.summary.gross_margin_pct}%` : "N/A"}</div></div>
                <div className="v2-kpi"><div className="v2-kpi-label">Open Alerts</div><div className="v2-kpi-value">{latest.summary.open_alert_count}</div></div>
              </div>
            </div>

            <div className="v2-grid-2">
              <div className="v2-card">
                <h3 className="v2-card-title">Risks &amp; Watchlist</h3>
                {latest.risks.length === 0 ? <p className="v2-card-sub">No active risks flagged.</p> : (
                  <div className="v2-list">
                    {latest.risks.map((r: any, i: number) => (
                      <div key={i} className="v2-list-item"><span className={`v2-badge ${r.severity}`}>{r.severity}</span> <strong>{r.area}</strong> — {r.text}</div>
                    ))}
                  </div>
                )}
              </div>
              <div className="v2-card">
                <h3 className="v2-card-title">Opportunities &amp; Pending Decisions</h3>
                <div className="v2-list">
                  {latest.opportunities.map((o: any, i: number) => (
                    <div key={`o${i}`} className="v2-list-item"><span className="v2-badge ok">opportunity</span> {o.text}</div>
                  ))}
                  {latest.pending_decisions.map((d: any, i: number) => (
                    <div key={`d${i}`} className="v2-list-item"><span className="v2-badge warn">decision</span> {d.label}</div>
                  ))}
                  {latest.opportunities.length === 0 && latest.pending_decisions.length === 0 && <p className="v2-card-sub">No pending decisions or opportunities detected.</p>}
                </div>
              </div>
            </div>
          </>
        )
      ) : (
        <div className="v2-card">
          <h3 className="v2-card-title">Monitoring Execution History</h3>
          {runs.length === 0 ? <div className="v2-empty">No monitoring scans executed yet.</div> : (
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>Type</th><th>Status</th><th>Checks</th><th>New Alerts</th><th>Updated</th><th>Started</th></tr></thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td>{r.run_type}</td>
                      <td><span className={`v2-badge ${r.status}`}>{r.status}</span></td>
                      <td>{r.checks_executed}</td>
                      <td>{r.alerts_created}</td>
                      <td>{r.alerts_updated}</td>
                      <td>{new Date(r.started_at).toLocaleString()}</td>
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
