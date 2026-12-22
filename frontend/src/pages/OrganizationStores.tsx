import { useCallback, useEffect, useState } from "react";
import { Building2, DatabaseBackup, Plus, ShieldCheck } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  createBackup,
  createStore,
  getAuditLogs,
  getBackups,
  getBranchComparison,
  getStores,
  restoreBackup,
  verifyBackup,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function OrganizationStores() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [tab, setTab] = useState<"stores" | "audit" | "backups">("stores");
  const [stores, setStores] = useState<any[]>([]);
  const [comparison, setComparison] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [backups, setBackups] = useState<any[]>([]);
  const [storeForm, setStoreForm] = useState({ code: "", name: "", city: "", store_type: "physical", is_primary: false });
  const [message, setMessage] = useState<{ type: "ok" | "error"; text: string } | null>(null);

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
      const [s, cmp] = await Promise.all([getStores(businessId), getBranchComparison(businessId)]);
      setStores(s);
      setComparison(cmp);
    } catch {
      /* ignore */
    }
    try { setLogs(await getAuditLogs(businessId)); } catch { /* viewer/analyst restricted */ }
    try { setBackups(await getBackups(businessId)); } catch { /* owner only */ }
  }, [businessId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleCreateStore(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId) return;
    try {
      await createStore(businessId, storeForm);
      setStoreForm({ code: "", name: "", city: "", store_type: "physical", is_primary: false });
      setMessage({ type: "ok", text: "Store branch created." });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Could not create store." });
    }
  }

  async function handleBackup() {
    if (!businessId) return;
    try {
      const b = await createBackup(businessId);
      setMessage({ type: "ok", text: `Backup ${b.backup_id} created (${b.total_records} records, SHA-256 ${b.sha256.slice(0, 12)}...). Credentials excluded.` });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Owner role required to create backups." });
    }
  }

  async function handleVerify(id: string) {
    if (!businessId) return;
    const res = await verifyBackup(businessId, id);
    setMessage({ type: res.valid ? "ok" : "error", text: `Backup verification ${res.valid ? "PASSED" : "FAILED"} (${res.total_records} records checked).` });
  }

  async function handleRestore(id: string, dryRun: boolean) {
    if (!businessId) return;
    const res = await restoreBackup(businessId, id, dryRun);
    setMessage({
      type: "ok",
      text: dryRun
        ? `Dry-run validated: would restore ${res.total_would_restore} missing record(s).`
        : `Restore applied: ${res.total_restored} record(s) recovered.`,
    });
  }

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">UPGRADE 7 · MULTI-STORE &amp; SECURITY</div>
          <h1>Organization, Branches, Audit &amp; Backups</h1>
          <p>
            Manage multiple retail branches, compare store performance, inspect immutable security audit logs,
            and create/verify/restore checksummed business backups.
          </p>
        </div>
      </div>

      {message && <div className={`v2-banner ${message.type}`}>{message.text}</div>}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "stores" ? "active" : ""}`} onClick={() => setTab("stores")}><Building2 size={12} /> Stores &amp; Branches ({stores.length})</button>
        <button className={`v2-tab ${tab === "audit" ? "active" : ""}`} onClick={() => setTab("audit")}><ShieldCheck size={12} /> Audit Logs ({logs.length})</button>
        <button className={`v2-tab ${tab === "backups" ? "active" : ""}`} onClick={() => setTab("backups")}><DatabaseBackup size={12} /> Backup &amp; Restore ({backups.length})</button>
      </div>

      {tab === "stores" ? (
        <div className="v2-grid-2">
          <form className="v2-card" onSubmit={handleCreateStore}>
            <h3 className="v2-card-title">Add Store Branch</h3>
            <div className="v2-list">
              <div className="v2-field"><label>Branch Code</label><input className="v2-input" value={storeForm.code} onChange={(e) => setStoreForm({ ...storeForm, code: e.target.value })} placeholder="e.g. HYD-01" required /></div>
              <div className="v2-field"><label>Store Name</label><input className="v2-input" value={storeForm.name} onChange={(e) => setStoreForm({ ...storeForm, name: e.target.value })} placeholder="Main Street Supermarket" required /></div>
              <div className="v2-field"><label>City</label><input className="v2-input" value={storeForm.city} onChange={(e) => setStoreForm({ ...storeForm, city: e.target.value })} /></div>
              <div className="v2-field">
                <label>Store Type</label>
                <select className="v2-select" value={storeForm.store_type} onChange={(e) => setStoreForm({ ...storeForm, store_type: e.target.value })}>
                  <option value="physical">Physical Store</option>
                  <option value="warehouse">Warehouse</option>
                  <option value="online">Online Fulfillment</option>
                  <option value="hybrid">Hybrid</option>
                </select>
              </div>
              <button className="v2-btn v2-btn-primary" type="submit"><Plus size={14} /> Add Branch</button>
            </div>
          </form>

          <div className="v2-card">
            <h3 className="v2-card-title">Branch Comparison</h3>
            {comparison?.inventory_safety && <p role="status">{comparison.inventory_safety.reason}</p>}
            {!comparison || comparison.branches.length === 0 ? (
              <div className="v2-empty">No branches configured yet.</div>
            ) : (
              <div className="v2-table-wrap">
                <table className="v2-table">
                  <thead><tr><th>Branch</th><th>Type</th><th>City</th><th>SKUs</th><th>Units</th><th>Attributed Rev</th></tr></thead>
                  <tbody>
                    {comparison.branches.map((b: any) => (
                      <tr key={b.store_id}>
                        <td><strong>{b.name}</strong><div style={{ fontSize: 10, color: "#7f8aa0" }}>{b.code}</div></td>
                        <td>{b.store_type}</td>
                        <td>{b.city || "—"}</td>
                        <td>{b.tracked_skus ?? "Unavailable"}</td>
                        <td>{b.inventory_units ?? "Unavailable"}</td>
                        <td>₹{Number(b.attributed_revenue).toLocaleString("en-IN")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : tab === "audit" ? (
        <div className="v2-card">
          <h3 className="v2-card-title">Security &amp; Operations Audit Trail</h3>
          {logs.length === 0 ? <div className="v2-empty">No audit events recorded yet (or owner/manager role required).</div> : (
            <div className="v2-table-wrap">
              <table className="v2-table">
                <thead><tr><th>Action</th><th>Resource</th><th>Summary</th><th>Timestamp</th></tr></thead>
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td><span className="v2-badge info">{l.action}</span></td>
                      <td>{l.resource_type}</td>
                      <td>{l.summary || "—"}</td>
                      <td>{new Date(l.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="v2-card">
          <div className="v2-row-between" style={{ marginBottom: 14 }}>
            <div>
              <h3 className="v2-card-title">Checksummed Backup &amp; Restore</h3>
              <p className="v2-card-sub" style={{ marginBottom: 0 }}>SHA-256 verified logical snapshots scoped to this business (integration credentials excluded).</p>
            </div>
            <button className="v2-btn v2-btn-primary" onClick={handleBackup}><DatabaseBackup size={14} /> Create Backup Now</button>
          </div>
          {backups.length === 0 ? <div className="v2-empty">No backups created yet (owner role required).</div> : (
            <div className="v2-list">
              {backups.map((b) => (
                <div key={b.backup_id} className="v2-list-item v2-row-between">
                  <div>
                    <strong>{b.backup_id}</strong>
                    <div style={{ fontSize: 11, color: "#8590a3", marginTop: 4 }}>
                      {b.total_records} records · {(b.size_bytes / 1024).toFixed(1)} KB · SHA-256: {b.sha256.slice(0, 16)}...
                    </div>
                  </div>
                  <div className="v2-actions">
                    <button className="v2-btn" onClick={() => handleVerify(b.backup_id)}>Verify</button>
                    <button className="v2-btn" onClick={() => handleRestore(b.backup_id, true)}>Dry-Run Restore</button>
                    <button className="v2-btn v2-btn-success" onClick={() => handleRestore(b.backup_id, false)}>Restore Missing</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
