import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAuth } from "../auth/AuthContext";
import { getCustomerIntelligenceV2 } from "../lib/dajisV2";
import "./DajisV2.css";

export default function CustomerIntelligenceV2Panel() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState<"segments" | "cohorts" | "basket">("segments");

  const load = useCallback(async () => {
    if (!businessId) return;
    try {
      setData(await getCustomerIntelligenceV2(businessId));
    } catch {
      setData({ error: "Owner, manager, or analyst role required for customer intelligence." });
    }
  }, [businessId]);

  useEffect(() => { load(); }, [load]);

  if (!data) return <div className="v2-empty">Loading Customer Intelligence 2.0...</div>;
  if (data.error) return <div className="v2-banner error">{data.error}</div>;

  const s = data.summary;
  const segChart = Object.entries(data.segments).map(([name, val]: [string, any]) => ({
    segment: name.replace("_", " "),
    count: val.count,
    revenue: Number(val.revenue),
  }));

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 5 · CUSTOMER INTELLIGENCE 2.0</div>
          <h1>RFM Segments, Cohorts, Churn, CLV &amp; Basket Affinity</h1>
          <p>Privacy-preserving customer behavior analytics with transparent methodology and masked PII.</p>
        </div>
        <button className="v2-btn" onClick={load}><RefreshCw size={14} /> Refresh</button>
      </div>

      <div className="v2-kpi-grid">
        <div className="v2-kpi"><div className="v2-kpi-label">Active Customers</div><div className="v2-kpi-value">{s.active_customers}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Repeat Purchase Rate</div><div className="v2-kpi-value">{s.repeat_purchase_rate_pct}%</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Average Order Value</div><div className="v2-kpi-value">₹{Number(s.average_order_value).toLocaleString("en-IN")}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Avg 12m CLV Estimate</div><div className="v2-kpi-value">₹{Number(s.average_clv_estimate).toLocaleString("en-IN")}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">At-Risk / Inactive</div><div className="v2-kpi-value">{s.at_risk_or_inactive_count}</div></div>
      </div>

      {data.limitations?.length > 0 && <div className="v2-banner warn">{data.limitations.join(" · ")}</div>}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "segments" ? "active" : ""}`} onClick={() => setTab("segments")}>RFM Segments</button>
        <button className={`v2-tab ${tab === "cohorts" ? "active" : ""}`} onClick={() => setTab("cohorts")}>Cohorts ({data.cohorts.length})</button>
        <button className={`v2-tab ${tab === "basket" ? "active" : ""}`} onClick={() => setTab("basket")}>Market Basket ({data.market_basket.pairs.length})</button>
      </div>

      {tab === "segments" ? (
        <div className="v2-card">
          <h3 className="v2-card-title">Segment Distribution</h3>
          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={segChart}>
                <CartesianGrid stroke="#252c39" strokeDasharray="3 3" />
                <XAxis dataKey="segment" stroke="#8590a3" fontSize={11} />
                <YAxis stroke="#8590a3" fontSize={11} />
                <Tooltip contentStyle={{ background: "#111620", border: "1px solid #2b3446" }} />
                <Bar dataKey="count" fill="#f58235" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="v2-card-sub" style={{ marginTop: 12 }}>Methodology: {data.methodology.clv_12m} | {data.methodology.churn_risk}</p>
        </div>
      ) : tab === "cohorts" ? (
        data.cohorts.length === 0 ? <div className="v2-empty">No customer cohort history available yet.</div> : (
          <div className="v2-card">
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>Cohort</th><th>Size</th><th>M0</th><th>M1</th><th>M2</th><th>M3</th><th>M4</th><th>M5</th></tr></thead>
                <tbody>
                  {data.cohorts.map((c: any) => (
                    <tr key={c.cohort_month}>
                      <td>{c.cohort_month}</td><td>{c.cohort_size}</td>
                      {["m0", "m1", "m2", "m3", "m4", "m5"].map((k) => <td key={k}>{c.retention_pct[k] != null ? `${c.retention_pct[k]}%` : "—"}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      ) : (
        <div className="v2-card">
          <h3 className="v2-card-title">Product Affinity / Frequently Bought Together</h3>
          {data.market_basket.pairs.length === 0 ? (
            <div className="v2-empty">No multi-item transaction pairs found yet.</div>
          ) : (
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>Product A</th><th>Product B</th><th>Co-occurrences</th><th>Support</th><th>Confidence A→B</th><th>Lift</th></tr></thead>
                <tbody>
                  {data.market_basket.pairs.map((p: any, i: number) => (
                    <tr key={i}>
                      <td>{p.product_a}</td><td>{p.product_b}</td><td>{p.co_occurrence_count}</td>
                      <td>{(p.support * 100).toFixed(1)}%</td><td>{(p.confidence_a_to_b * 100).toFixed(1)}%</td><td><strong>{p.lift}×</strong></td>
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
