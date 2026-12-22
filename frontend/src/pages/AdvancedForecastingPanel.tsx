import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useAuth } from "../auth/AuthContext";
import { getAdvancedForecast, getAdvancedInventory } from "../lib/dajisV2";
import { money, quantity } from "../lib/format";
import "./DajisV2.css";

export default function AdvancedForecastingPanel() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [scope, setScope] = useState("organization");
  const [granularity, setGranularity] = useState("daily");
  const [horizon, setHorizon] = useState(14);
  const [sku, setSku] = useState("");
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [skus, setSkus] = useState<{ sku: string; product_name: string }[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!businessId) return;
    let active = true;
    getAdvancedInventory(businessId).then(res => { if (active) setSkus(res.items ?? []); })
      .catch(() => { if (active) setError("Could not load the product catalogue."); });
    return () => { active = false; };
  }, [businessId]);

  const load = useCallback(async () => {
    if (!businessId) return;
    if (scope === "sku" && !sku) { setData(null); return; }
    setBusy(true);
    setError("");
    try {
      const res = await getAdvancedForecast(businessId, {
        scope,
        sku: scope === "sku" ? sku || undefined : undefined,
        granularity,
        horizon_days: horizon,
      });
      setData(res);
    } catch {
      setData(null);
      setError("Unable to load forecasting data.");
    } finally {
      setBusy(false);
    }
  }, [businessId, scope, sku, granularity, horizon]);

  useEffect(() => { load(); }, [load]);

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 3 · ADVANCED AI FORECASTING</div>
          <h1>Model-Selection &amp; Backtested Forecasting</h1>
          <p>
            Automatically evaluates Moving Average, Seasonal Naive, Exponential Smoothing, Holt Trend,
            Linear+Seasonal Regression, AR(1), and a performance-weighted Ensemble via rolling backtesting.
          </p>
        </div>
        <div className="v2-actions">
          <select className="v2-select" value={scope} onChange={(e) => setScope(e.target.value)}>
            <option value="organization">Organization</option>
            <option value="sku">Individual SKU</option>
          </select>
          {scope === "sku" && <select aria-label="Product SKU" className="v2-select" value={sku} onChange={e => setSku(e.target.value)}>
            <option value="">Select SKU</option>
            {skus.map(item => <option key={item.sku} value={item.sku}>{item.sku} — {item.product_name}</option>)}
          </select>}
          <select className="v2-select" value={granularity} onChange={(e) => setGranularity(e.target.value)}>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
          <select className="v2-select" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={28}>28 days</option>
          </select>
          <button className="v2-btn v2-btn-primary" onClick={load} disabled={busy}><RefreshCw size={14} /> Run</button>
        </div>
      </div>

      {error ? <div className="v2-banner error" role="alert">{error}</div> : !data ? (
        <div className="v2-empty">{scope === "sku" && !sku ? "Select a SKU to forecast." : "Running forecasting models..."}</div>
      ) : data.status !== "ok" ? (
        <div className="v2-banner warn">{data.limitations?.join(" ") || "Insufficient history to generate forecast."}</div>
      ) : (
        <>
          <div className="v2-kpi-grid">
            <div className="v2-kpi"><div className="v2-kpi-label">Selected Best Model</div><div className="v2-kpi-value" style={{ fontSize: 15 }}>{data.selected_model}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Predicted Total ({horizon}d)</div><div className="v2-kpi-value">{data.metric === "units" ? `${quantity(data.total_predicted)} units` : data.metric === "revenue" ? money(data.total_predicted) : quantity(data.total_predicted)}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Backtest WAPE</div><div className="v2-kpi-value">{data.error_metrics.wape_pct ?? "—"}%</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">Confidence Quality</div><div className="v2-kpi-value" style={{ textTransform: "uppercase", fontSize: 17 }}>{data.confidence_quality}</div></div>
            <div className="v2-kpi"><div className="v2-kpi-label">History Days</div><div className="v2-kpi-value">{data.history_days}</div></div>
          </div>

          <div className="v2-card">
            <h3 className="v2-card-title">Forecast Horizon with 80% / 95% Prediction Intervals</h3>
            <p className="v2-card-sub">{data.uncertainty_explanation}</p>
            <div style={{ height: 300 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.forecast}>
                  <CartesianGrid stroke="#252c39" strokeDasharray="3 3" />
                  <XAxis dataKey="date" stroke="#8590a3" fontSize={11} />
                  <YAxis stroke="#8590a3" fontSize={11} />
                  <Tooltip contentStyle={{ background: "#111620", border: "1px solid #2b3446", color: "#f1f5f9" }} itemStyle={{ color: "#f1f5f9" }} labelStyle={{ color: "#f1f5f9" }} />
                  <Area type="monotone" dataKey="upper_95" stroke="none" fill="#f5823518" name="Upper 95%" />
                  <Area type="monotone" dataKey="lower_95" stroke="none" fill="#0c0f15" name="Lower 95%" />
                  <Area type="monotone" dataKey="upper_80" stroke="#f9a65a" fill="#f5823540" name="Upper 80%" />
                  <Area type="monotone" dataKey="lower_80" stroke="#f9a65a" fill="#0c0f15" name="Lower 80%" />
                  <Area type="monotone" dataKey="predicted" stroke="#f58235" fill="#f5823530" strokeWidth={2} name="Predicted" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="v2-card">
            <h3 className="v2-card-title">Backtest Model Comparison (Ranked by MAE)</h3>
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>Model</th><th>MAE</th><th>RMSE</th><th>WAPE %</th><th>MAPE %</th></tr></thead>
                <tbody>
                  {data.model_comparison.map((m: any) => (
                    <tr key={m.model}>
                      <td><strong>{m.model}</strong> {m.model === data.selected_model && <span className="v2-badge ok">selected</span>}</td>
                      <td>{m.mae}</td><td>{m.rmse}</td><td>{m.wape_pct ?? "—"}</td><td>{m.mape_pct ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          {data.limitations?.length > 0 && <div className="v2-banner warn">{data.limitations.join(" · ")}</div>}
        </>
      )}
    </div>
  );
}
