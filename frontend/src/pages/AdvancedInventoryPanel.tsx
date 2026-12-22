import InventoryObservations from "./InventoryObservations";
import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Truck } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { getAdvancedInventory, getPurchaseOrders, getSuppliers } from "../lib/dajisV2";
import { label, money, quantity } from "../lib/format";
import "./DajisV2.css";

export default function AdvancedInventoryPanel() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [data, setData] = useState<any>(null);
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [pos, setPos] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"health" | "replenish" | "expiry" | "po">("health");

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
    const [inv, sup, poList] = await Promise.all([
      getAdvancedInventory(businessId),
      getSuppliers(businessId),
      getPurchaseOrders(businessId),
    ]);
    setData(inv);
    setSuppliers(sup);
    setPos(poList);
    setError("");
    } catch { setError("Unable to load inventory, suppliers or purchase orders."); }
  }, [businessId]);

  useEffect(() => { loadAll(); }, [loadAll]);

  if (!data) return <div className="v2-empty">{error || "Loading advanced inventory intelligence..."} {error && <button onClick={loadAll}>Retry</button>}</div>;
  const s = data.summary;

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 2 · INVENTORY INTELLIGENCE 2.0</div>
          <h1>Smart Inventory &amp; Replenishment</h1>
          <p>Stockout prediction, overstock, dead stock, batch expiry risk, turnover, DOI, safety stock, and evidence-backed replenishment.</p>
        </div>
        <button className="v2-btn" onClick={loadAll}><RefreshCw size={14} /> Refresh</button>
      </div>
      {error && <div className="v2-banner error" role="alert">{error}</div>}

      {data.inventory_safety?.status !== "unverified" && <div className="v2-kpi-grid">
        <div className="v2-kpi"><div className="v2-kpi-label">Inventory Value</div><div className="v2-kpi-value">₹{Number(s.total_inventory_value).toLocaleString("en-IN")}</div><div className="v2-kpi-sub">{s.unvalued_sku_count} unvalued SKU(s)</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Out of Stock / Risk</div><div className="v2-kpi-value">{s.out_of_stock_count} / {s.stockout_risk_count}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Overstock / Dead Stock</div><div className="v2-kpi-value">{s.overstock_count} / {s.dead_stock_count}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Expired / Near-Expiry</div><div className="v2-kpi-value">{s.expired_count} / {s.near_expiry_count}</div></div>
        <div className="v2-kpi"><div className="v2-kpi-label">Replenishment Est.</div><div className="v2-kpi-value">₹{Number(s.recommended_replenishment_cost).toLocaleString("en-IN")}</div></div>
      </div>}

      {data.inventory_safety?.status !== "unverified" && data.limitations?.length > 0 && (
        <div className="v2-banner warn">{data.limitations.join(" · ")}</div>
      )}

      <div className="v2-tabs">
        {data.inventory_safety?.status === "unverified" ? (
          <button className={`v2-tab ${tab !== "po" ? "active" : ""}`} onClick={() => setTab("health")}>Source observations</button>
        ) : <>
        <button className={`v2-tab ${tab === "health" ? "active" : ""}`} onClick={() => setTab("health")}>SKU Health ({data.items.length})</button>
        <button className={`v2-tab ${tab === "replenish" ? "active" : ""}`} onClick={() => setTab("replenish")}>Replenishment Plan ({data.replenishment_plan.length})</button>
        <button className={`v2-tab ${tab === "expiry" ? "active" : ""}`} onClick={() => setTab("expiry")}>Batch &amp; Expiry Risks ({data.expiry_risks.length})</button>
        </>}
        <button className={`v2-tab ${tab === "po" ? "active" : ""}`} onClick={() => setTab("po")}><Truck size={12} /> Suppliers &amp; POs ({pos.length})</button>
      </div>

      {data.inventory_safety?.status === "unverified" && tab !== "po" ? (
        <InventoryObservations reason={data.inventory_safety.reason} observations={data.observations} />
      ) : tab === "health" ? (
        <div className="v2-card">
          <div className="v2-table-wrap inventory-health-table">
            <table className="v2-table">
              <thead><tr><th>SKU</th><th>Product</th><th>On Hand</th><th>Avail / Incoming</th><th>DOI (d)</th><th>Safety / ROP</th><th>Risk</th></tr></thead>
              <tbody>
                {data.items.map((it: any) => (
                  <tr key={it.sku}>
                    <td>{it.sku}</td>
                    <td>{it.product_name}</td>
                    <td>{quantity(it.quantity_on_hand)} {it.unit}</td>
                    <td>{quantity(it.available_quantity)} / {quantity(it.incoming_quantity)}</td>
                    <td>{it.days_of_inventory ?? "—"}</td>
                    <td>{it.safety_stock ?? "—"} / {it.reorder_point ?? "—"}</td>
                    <td><span className={`v2-badge ${it.risk_level === "critical" ? "critical" : it.risk_level === "high" ? "high" : it.risk_level === "medium" ? "medium" : "ok"}`}>{label(it.risk_level)}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : tab === "replenish" ? (
        data.replenishment_plan.length === 0 ? (
          <div className="v2-empty">No SKUs currently require replenishment based on verified demand and stock evidence.</div>
        ) : (
          <div className="v2-list">
            {data.replenishment_plan.map((r: any) => (
              <div key={r.sku} className="v2-list-item">
                <div className="v2-row-between">
                  <strong>{r.product_name} ({r.sku})</strong>
                  <span className={`v2-badge ${r.eligible_for_auto_quantity ? "ok" : "warn"}`}>
                    {r.eligible_for_auto_quantity ? `Order ${quantity(r.recommended_order_quantity)} ${r.unit}` : "Insufficient demand data"}
                  </span>
                </div>
                <p style={{ fontSize: 11.5, color: "#9aa5b8", margin: "6px 0 4px" }}>{r.explanation}</p>
                <div style={{ fontSize: 10.5, color: "#f5a56c" }}>{r.financial_impact}</div>
              </div>
            ))}
          </div>
        )
      ) : tab === "expiry" ? (
        data.expiry_risks.length === 0 ? (
          <div className="v2-empty">No batch expiry risks recorded. Upload store/batch inventory with expiry dates to track shelf life.</div>
        ) : (
          <div className="v2-card">
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>SKU</th><th>Batch / Lot</th><th>Expiry Date</th><th>Days Left</th><th>Qty</th><th>Status</th></tr></thead>
                <tbody>
                  {data.expiry_risks.map((e: any, i: number) => (
                    <tr key={i}>
                      <td>{e.sku}</td><td>{e.batch_number || e.lot_number || "—"}</td><td>{e.expiry_date}</td>
                      <td>{e.days_to_expiry}</td><td>{e.quantity}</td>
                      <td><span className={`v2-badge ${e.status === "expired" ? "critical" : "warn"}`}>{e.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )
      ) : (
        <div className="v2-grid-2">
          <div className="v2-card">
            <h3 className="v2-card-title">Suppliers ({suppliers.length})</h3>
            {suppliers.length === 0 ? <div className="v2-empty">No suppliers registered yet.</div> : (
              <div className="v2-list">
                {suppliers.map((sup) => (
                  <div key={sup.id} className="v2-list-item v2-row-between">
                    <div><strong>{sup.name}</strong><div style={{ fontSize: 11, color: "#7f8aa0" }}>Lead time: {sup.default_lead_time_days}d</div></div>
                    <span className="v2-badge ok">active</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="v2-card">
            <h3 className="v2-card-title">Purchase Orders ({pos.length})</h3>
            {pos.length === 0 ? <div className="v2-empty">No purchase orders created yet.</div> : (
              <div className="v2-list">
                {pos.map((po) => (
                  <div key={po.id} className="v2-list-item v2-row-between">
                    <div><strong>{po.po_number}</strong><div style={{ fontSize: 11, color: "#7f8aa0" }}>{money(po.total_cost)} · {po.items.length} item(s)</div></div>
                    <span className="v2-badge info">{po.status}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
