import { useCallback, useEffect, useState } from "react";
import { Check, Calculator, X } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { label, money } from "../lib/format";
import {
  decidePricingScenario,
  getPricingIntelligence,
  getPricingScenarios,
  simulatePricingScenario,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function PricingIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [data, setData] = useState<any>(null);
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [targetMargin, setTargetMargin] = useState(20);
  const [marginInput, setMarginInput] = useState("20");
  const [aboveOnly, setAboveOnly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [simForm, setSimForm] = useState({ sku: "", proposed_price: "", assumed_elasticity: "-1.2", horizon_days: "30" });
  const [simResult, setSimResult] = useState<any>(null);
  const [message, setMessage] = useState<{ type: "ok" | "error"; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
      const [pi, sc] = await Promise.all([
        getPricingIntelligence(businessId, targetMargin),
        getPricingScenarios(businessId),
      ]);
      setData(pi);
      setScenarios(sc);
      if (pi.items?.length) {
        setSimForm((p) => (p.sku ? p : { ...p, sku: pi.items[0].sku }));
      }
    } catch {
      setMessage({ type: "error", text: "Unable to load pricing intelligence (requires owner/manager/analyst role)." });
    }
  }, [businessId, targetMargin]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleSimulate(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId || saving) return;
    setSaving(true);
    try {
      const res = await simulatePricingScenario(businessId, {
        sku: simForm.sku,
        proposed_price: Number(simForm.proposed_price),
        assumed_elasticity: Number(simForm.assumed_elasticity),
        horizon_days: Number(simForm.horizon_days),
        save: true,
      });
      setSimResult(res);
      setMessage({ type: "ok", text: res.reused_existing_draft ? "An identical draft already exists." : "Scenario saved as a draft awaiting owner approval. Live POS prices are untouched." });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Simulation failed." });
    } finally {
      setSaving(false);
    }
  }

  async function handleDecision(id: string, decision: "approved" | "rejected") {
    if (!businessId) return;
    try {
      await decidePricingScenario(businessId, id, decision);
      setMessage({ type: "ok", text: `Scenario marked as ${decision}.` });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Only business owners can approve pricing scenarios." });
    }
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 11 · SMART PRICING</div>
          <h1>Pricing Intelligence &amp; What-If Scenarios</h1>
          <p>
            Analyze gross margins, minimum price floors, discount impact, and matched competitor gaps.
            All scenarios clearly disclose assumptions and require explicit owner approval.
          </p>
        </div>
        <form className="v2-actions" onSubmit={e => {
          e.preventDefault();
          const value = Number(marginInput);
          if (value >= 1 && value <= 90) setTargetMargin(value);
        }}>
          <label style={{ fontSize: 11, color: "#8c96a8" }}>Target Margin %</label>
          <input aria-label="Target margin percent" className="v2-input" style={{ width: 80 }} type="number" min={1} max={90} step="any" required value={marginInput} onChange={e => setMarginInput(e.target.value)} />
          <button className="v2-btn" type="submit">Apply</button>
        </form>
      </div>

      {message && <div className={`v2-banner ${message.type}`}>{message.text}</div>}

      {data && (
        <>
          <div className="v2-kpi-grid">
            <div className="v2-kpi"><div className="v2-kpi-label">Blended Gross Margin</div><div className="v2-kpi-value">{data.summary.blended_gross_margin_pct != null ? `${data.summary.blended_gross_margin_pct}%` : "N/A"}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Covered Gross Profit (30d)</div><div className="v2-kpi-value">₹{Number(data.summary.total_gross_profit_covered).toLocaleString("en-IN")}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Discounts Given (30d)</div><div className="v2-kpi-value">₹{Number(data.summary.total_discounts_period).toLocaleString("en-IN")}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Low Margin SKUs</div><div className="v2-kpi-value">{data.summary.low_margin_count}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Above Market SKUs</div><div className="v2-kpi-value">{data.summary.overpriced_vs_market_count}</div></div>
          </div>

          <div className="v2-grid-2">
            <form className="v2-card" onSubmit={handleSimulate}>
              <h3 className="v2-card-title"><Calculator size={15} style={{ verticalAlign: "middle" }} /> What-If Price Simulator</h3>
              <p className="v2-card-sub">Estimate demand, revenue, and profit impact under an explicit elasticity assumption.</p>
              <div className="v2-form">
                <div className="v2-field">
                  <label>SKU</label>
                  <select className="v2-select" value={simForm.sku} onChange={(e) => setSimForm({ ...simForm, sku: e.target.value })}>
                    {data.items.map((it: any) => <option key={it.sku} value={it.sku}>{it.sku} — {it.product_name} ({money(it.selling_price)})</option>)}
                  </select>
                </div>
                <div className="v2-field"><label>Proposed Price (₹)</label><input className="v2-input" type="number" step="0.01" value={simForm.proposed_price} onChange={(e) => setSimForm({ ...simForm, proposed_price: e.target.value })} required /></div>
                <div className="v2-field"><label>Assumed Elasticity</label><input className="v2-input" type="number" step="0.1" value={simForm.assumed_elasticity} onChange={(e) => setSimForm({ ...simForm, assumed_elasticity: e.target.value })} /></div>
                <div className="v2-field"><label>Horizon (days)</label><input className="v2-input" type="number" value={simForm.horizon_days} onChange={(e) => setSimForm({ ...simForm, horizon_days: e.target.value })} /></div>
              </div>
              <button className="v2-btn v2-btn-primary" style={{ marginTop: 12 }} type="submit" disabled={saving || !simForm.sku}>Run What-If Scenario</button>
              {simResult && (
                <div className="v2-banner warn" style={{ marginTop: 12, flexDirection: "column" }}>
                  <strong>{simResult.product_name}: ₹{simResult.current_price} → ₹{simResult.proposed_price} ({simResult.price_delta_pct > 0 ? "+" : ""}{simResult.price_delta_pct}%)</strong>
                  <span>Demand Δ: {simResult.estimated_demand_delta_pct}% · Revenue Δ: ₹{simResult.estimated_revenue_delta} · Profit Δ: {simResult.estimated_profit_delta ? `₹${simResult.estimated_profit_delta}` : "N/A"}</span>
                  <span style={{ fontSize: 10.5 }}>{simResult.assumptions.warning}</span>
                </div>
              )}
            </form>

            <div className="v2-card">
              <h3 className="v2-card-title">Saved Scenarios (Owner Approval Queue)</h3>
              {scenarios.length === 0 ? (
                <div className="v2-empty">No pricing scenarios saved yet.</div>
              ) : (
                <div className="v2-list">
                  {scenarios.slice(0, 6).map((s) => (
                    <div key={s.id} className="v2-list-item v2-row-between">
                      <div>
                        <strong>{s.name}</strong> <span className={`v2-badge ${s.status}`}>{s.status}</span>
                        <div style={{ fontSize: 11, color: "#8590a3", marginTop: 4 }}>
                          Rev Δ: ₹{s.estimated_revenue_delta} · Profit Δ: {s.estimated_profit_delta ? `₹${s.estimated_profit_delta}` : "N/A"}
                        </div>
                      </div>
                      {s.status === "draft" && (
                        <div className="v2-actions">
                          <button className="v2-btn v2-btn-success" onClick={() => handleDecision(s.id, "approved")}><Check size={13} /> Approve</button>
                          <button className="v2-btn v2-btn-danger" onClick={() => handleDecision(s.id, "rejected")}><X size={13} /></button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="v2-card">
            <h3 className="v2-card-title">SKU Margin &amp; Competitor Gap Matrix</h3>
            <label><input type="checkbox" checked={aboveOnly} onChange={e => setAboveOnly(e.target.checked)} /> Above market only</label>
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>SKU</th><th>Product</th><th>Price</th><th>Cost</th><th>Margin %</th><th>Floor Price</th><th>Comp Avg</th><th>Signal</th></tr></thead>
                <tbody>
                  {data.items.filter((it: any) => !aboveOnly || it.is_above_market).map((it: any) => (
                    <tr key={it.sku}>
                      <td>{it.sku}</td>
                      <td>{it.product_name}</td>
                      <td>{money(it.selling_price)}</td>
                      <td>{it.cost_price != null ? money(it.cost_price) : "—"}</td>
                      <td>{it.gross_margin_pct != null ? `${it.gross_margin_pct}%` : "—"}</td>
                      <td>{it.minimum_price_floor ? `₹${it.minimum_price_floor}` : "—"}</td>
                      <td>{it.competitor_avg_price != null ? `₹${it.competitor_avg_price}` : "—"}</td>
                      <td><span className={`v2-badge ${it.signal === "low_margin" || it.signal === "above_market" ? "warn" : "ok"}`}>{label(it.signal)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
