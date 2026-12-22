import { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { runCollaboration } from "../lib/dajisV2";
import "./DajisV2.css";

export default function DataQualityHub() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [audit, setAudit] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const runAudit = useCallback(async () => {
    if (!businessId) return;
    setBusy(true);
    setError("");
    try {
      const res = await runCollaboration(businessId, "Audit data quality and completeness across all modules");
      setAudit(res);
    } catch {
      setAudit(null);
      setError("Unable to run the data-quality audit. Please try again.");
    } finally {
      setBusy(false);
    }
  }, [businessId]);

  useEffect(() => { runAudit(); }, [runAudit]);

  const dqTask = audit?.tasks?.find((t: any) => t.specialist_key === "data_quality");
  const metrics = dqTask?.outputs?.metrics;

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">EVIDENCE &amp; PROVENANCE</div>
          <h1>Data Quality &amp; Transparency Hub</h1>
          <p>Live audit of catalogue coverage, cost-price completeness, sales history, and source freshness across DAJIS 2.0.</p>
        </div>
        <button className="v2-btn v2-btn-primary" onClick={runAudit} disabled={busy}><RefreshCw size={14} /> Re-Run Audit</button>
      </div>

      {metrics && (
        <div className="v2-kpi-grid">
          <div className="v2-kpi"><div className="v2-kpi-label">Quality Score</div><div className="v2-kpi-value">{metrics.score}/100</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Catalogue Products</div><div className="v2-kpi-value">{metrics.total_products}</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Missing Cost Prices</div><div className="v2-kpi-value">{metrics.missing_cost_count}</div></div>
          <div className="v2-kpi"><div className="v2-kpi-label">Sales Line Items</div><div className="v2-kpi-value">{metrics.sales_line_count}</div></div>
        </div>
      )}

      {error ? <div className="v2-banner error" role="alert">{error} <button onClick={runAudit}>Retry</button></div> : !audit || busy ? (
        <div className="v2-empty">Running live data-quality audit across connected business records...</div>
      ) : audit.data_limitations?.length > 0 ? (
        <div className="v2-card">
          <h3 className="v2-card-title"><ShieldAlert size={15} style={{ verticalAlign: "middle" }} /> Detected Data Limitations &amp; Gaps</h3>
          <div className="v2-list">
            {audit.data_limitations.map((lim: string, i: number) => (
              <div key={i} className="v2-list-item" style={{ fontSize: 12 }}>{lim}</div>
            ))}
          </div>
        </div>
      ) : (
        <div className="v2-banner ok">No major data-quality limitations detected across current connected records.</div>
      )}
    </div>
  );
}
