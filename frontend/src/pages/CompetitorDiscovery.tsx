import { useCallback, useEffect, useState } from "react";
import { Check, MapPin, Pause, Plus, Search, X } from "lucide-react";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { useAuth } from "../auth/AuthContext";
import {
  addCompetitorCandidate,
  createProductMatch,
  getCompetitorCandidates,
  getCompetitorComparisons,
  reviewCompetitorCandidate,
  searchCompetitors,
} from "../lib/dajisV2";
import "./DajisV2.css";

export default function CompetitorDiscovery() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [tab, setTab] = useState<"discover" | "map" | "compare">("discover");
  const [city, setCity] = useState("Hyderabad, India");
  const [bizType, setBizType] = useState("supermarket");
  const [candidates, setCandidates] = useState<any[]>([]);
  const [comparisons, setComparisons] = useState<any[]>([]);
  const [message, setMessage] = useState<{ type: "ok" | "warn" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const [manualName, setManualName] = useState("");
  const [manualChannel, setManualChannel] = useState("online_retailer");
  const [manualWebsite, setManualWebsite] = useState("");

  const [matchForm, setMatchForm] = useState({
    competitor_id: "",
    local_sku: "",
    competitor_product_name: "",
    gtin_ean_upc: "",
    brand: "",
    package_size: "",
    observed_price: "",
    source_name: "manual_observation",
  });

  const loadAll = useCallback(async () => {
    if (!businessId) return;
    try {
      const [c, comp] = await Promise.all([
        getCompetitorCandidates(businessId),
        getCompetitorComparisons(businessId),
      ]);
      setCandidates(c);
      setComparisons(comp);
    } catch {
      setMessage({ type: "error", text: "Could not load competitor discovery records." });
    }
  }, [businessId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleDiscover(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId) return;
    setBusy(true);
    try {
      const res = await searchCompetitors(businessId, { city, business_type: bizType });
      setMessage({ type: res.status === "ok" ? "ok" : "warn", text: res.message });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Discovery request failed." });
    } finally {
      setBusy(false);
    }
  }

  async function handleAddManual(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId || !manualName.trim()) return;
    await addCompetitorCandidate(businessId, {
      name: manualName,
      discovery_channel: manualChannel,
      website_url: manualWebsite || undefined,
      city: city.split(",")[0].trim(),
      source_name: "manual_entry",
    });
    setManualName("");
    setManualWebsite("");
    setMessage({ type: "ok", text: "Candidate added for verification & owner approval." });
    await loadAll();
  }

  async function handleReview(id: string, decision: "approved" | "rejected" | "paused") {
    if (!businessId) return;
    await reviewCompetitorCandidate(businessId, id, decision);
    setMessage({ type: "ok", text: `Candidate marked as ${decision}.` });
    await loadAll();
  }

  async function handleCreateMatch(e: React.FormEvent) {
    e.preventDefault();
    if (!businessId) return;
    try {
      const res = await createProductMatch(businessId, {
        ...matchForm,
        observed_price: matchForm.observed_price ? Number(matchForm.observed_price) : undefined,
      });
      setMessage({ type: "ok", text: `Product matched as '${res.match_classification}' (score ${res.match_score}/100).` });
      setMatchForm({ ...matchForm, local_sku: "", competitor_product_name: "", observed_price: "" });
      await loadAll();
    } catch (err: any) {
      setMessage({ type: "error", text: err?.response?.data?.detail || "Product matching failed." });
    }
  }

  const approvedCandidates = candidates.filter((c) => c.verification_status === "approved" && c.promoted_competitor_id);
  const mapPoints = candidates.filter((c) => c.latitude != null && c.longitude != null);

  return (
    <div className="v2-page">
      <div className="v2-header">
        <div>
          <div className="v2-eyebrow">GLOBAL COMPETITOR DISCOVERY</div>
          <h1>DISCOVER → VERIFY → APPROVE → TRACK → ANALYSE</h1>
          <p>
            Identify nearby physical stores via OpenStreetMap or add online retailers &amp; marketplaces manually.
            Only owner-approved competitors enter active tracking and product-matching price comparisons.
          </p>
        </div>
      </div>

      {message && <div className={`v2-banner ${message.type}`}>{message.text}</div>}

      <div className="v2-tabs">
        <button className={`v2-tab ${tab === "discover" ? "active" : ""}`} onClick={() => setTab("discover")}>
          Candidates ({candidates.length})
        </button>
        <button className={`v2-tab ${tab === "map" ? "active" : ""}`} onClick={() => setTab("map")}>
          Map Coordinates ({mapPoints.length})
        </button>
        <button className={`v2-tab ${tab === "compare" ? "active" : ""}`} onClick={() => setTab("compare")}>
          Product Matching &amp; Prices ({comparisons.length})
        </button>
      </div>

      {tab === "discover" ? (
        <>
          <div className="v2-grid-2">
            <form className="v2-card" onSubmit={handleDiscover}>
              <h3 className="v2-card-title">Discover Nearby Physical Competitors</h3>
              <p className="v2-card-sub">Powered by free public OpenStreetMap Nominatim + Overpass APIs.</p>
              <div className="v2-form">
                <div className="v2-field"><label>City / Area</label><input className="v2-input" value={city} onChange={(e) => setCity(e.target.value)} /></div>
                <div className="v2-field"><label>Business Type</label><input className="v2-input" value={bizType} onChange={(e) => setBizType(e.target.value)} /></div>
              </div>
              <button className="v2-btn v2-btn-primary" style={{ marginTop: 12 }} disabled={busy}>
                <Search size={14} /> {busy ? "Searching..." : "Discover Competitors"}
              </button>
            </form>

            <form className="v2-card" onSubmit={handleAddManual}>
              <h3 className="v2-card-title">Add Online / Manual Competitor Candidate</h3>
              <p className="v2-card-sub">Add local chains, online grocers, or authorized marketplaces.</p>
              <div className="v2-form">
                <div className="v2-field"><label>Name</label><input className="v2-input" value={manualName} onChange={(e) => setManualName(e.target.value)} required /></div>
                <div className="v2-field">
                  <label>Channel</label>
                  <select className="v2-select" value={manualChannel} onChange={(e) => setManualChannel(e.target.value)}>
                    <option value="online_retailer">Online Retailer</option>
                    <option value="marketplace">Marketplace</option>
                    <option value="local_chain">Local Chain</option>
                    <option value="nearby_physical">Nearby Physical</option>
                  </select>
                </div>
                <div className="v2-field"><label>Website URL</label><input className="v2-input" value={manualWebsite} onChange={(e) => setManualWebsite(e.target.value)} placeholder="https://..." /></div>
              </div>
              <button className="v2-btn" style={{ marginTop: 12 }}><Plus size={14} /> Add Candidate</button>
            </form>
          </div>

          <div className="v2-card">
            <h3 className="v2-card-title">Candidate Review Queue</h3>
            {candidates.length === 0 ? (
              <div className="v2-empty">No candidates discovered yet. Run discovery or add a competitor manually.</div>
            ) : (
              <div className="v2-table-wrap">
                <table className="v2-table">
                  <thead>
                    <tr><th>Business</th><th>Channel</th><th>Location</th><th>Source &amp; Confidence</th><th>Status</th><th>Owner Action</th></tr>
                  </thead>
                  <tbody>
                    {candidates.map((c) => (
                      <tr key={c.id}>
                        <td><strong>{c.name}</strong><div style={{ fontSize: 10.5, color: "#7f8aa0" }}>{c.website_url || c.business_type}</div></td>
                        <td>{c.discovery_channel}</td>
                        <td>{c.address || c.city || "—"}</td>
                        <td>{c.source_name}<div style={{ fontSize: 10.5, color: "#7f8aa0" }}>{Math.round(c.confidence_score * 100)}% ({c.confidence_label})</div></td>
                        <td><span className={`v2-badge ${c.verification_status}`}>{c.verification_status}</span></td>
                        <td>
                          <div className="v2-actions">
                            <button className="v2-btn v2-btn-success" onClick={() => handleReview(c.id, "approved")} title="Approve"><Check size={13} /></button>
                            <button className="v2-btn" onClick={() => handleReview(c.id, "paused")} title="Pause"><Pause size={13} /></button>
                            <button className="v2-btn v2-btn-danger" onClick={() => handleReview(c.id, "rejected")} title="Reject"><X size={13} /></button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : tab === "map" ? (
        <div className="v2-card">
          <h3 className="v2-card-title"><MapPin size={15} style={{ verticalAlign: "middle" }} /> Geospatial Competitor Plot</h3>
          <p className="v2-card-sub">Coordinates of discovered candidates (latitude / longitude).</p>
          {mapPoints.length === 0 ? (
            <div className="v2-empty">No geocoded candidates yet. Run nearby OpenStreetMap discovery or add coordinates manually.</div>
          ) : (
            <div style={{ height: 340 }}>
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 20, right: 20, bottom: 20, left: 20 }}>
                  <CartesianGrid stroke="#252c39" />
                  <XAxis type="number" dataKey="longitude" name="Longitude" stroke="#8590a3" domain={["auto", "auto"]} />
                  <YAxis type="number" dataKey="latitude" name="Latitude" stroke="#8590a3" domain={["auto", "auto"]} />
                  <Tooltip cursor={{ strokeDasharray: "3 3" }} contentStyle={{ background: "#111620", border: "1px solid #2b3446" }} />
                  <Scatter name="Competitors" data={mapPoints} fill="#f58235" />
                </ScatterChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      ) : (
        <div className="v2-list" style={{ gap: 16 }}>
          <form className="v2-card" onSubmit={handleCreateMatch}>
            <h3 className="v2-card-title">Record Competitor Product Match</h3>
            <p className="v2-card-sub">Automatically classifies exact / high-confidence / low-confidence / unmatched using GTIN/EAN/SKU/brand/size.</p>
            <div className="v2-list">
              <div className="v2-field">
                <label>Approved Competitor</label>
                <select className="v2-select" value={matchForm.competitor_id} onChange={(e) => setMatchForm({ ...matchForm, competitor_id: e.target.value })} required>
                  <option value="">Select approved competitor</option>
                  {approvedCandidates.map((c) => <option key={c.id} value={c.promoted_competitor_id}>{c.name}</option>)}
                </select>
              </div>
              <div className="v2-field"><label>Your Local SKU</label><input className="v2-input" value={matchForm.local_sku} onChange={(e) => setMatchForm({ ...matchForm, local_sku: e.target.value })} required /></div>
              <div className="v2-field"><label>Competitor Product Name</label><input className="v2-input" value={matchForm.competitor_product_name} onChange={(e) => setMatchForm({ ...matchForm, competitor_product_name: e.target.value })} required /></div>
              <div className="v2-form">
                <div className="v2-field"><label>GTIN / EAN / Barcode</label><input className="v2-input" value={matchForm.gtin_ean_upc} onChange={(e) => setMatchForm({ ...matchForm, gtin_ean_upc: e.target.value })} /></div>
                <div className="v2-field"><label>Package Size</label><input className="v2-input" value={matchForm.package_size} onChange={(e) => setMatchForm({ ...matchForm, package_size: e.target.value })} placeholder="e.g. 1kg" /></div>
                <div className="v2-field"><label>Observed Price (₹)</label><input className="v2-input" type="number" step="0.01" value={matchForm.observed_price} onChange={(e) => setMatchForm({ ...matchForm, observed_price: e.target.value })} /></div>
              </div>
              <button className="v2-btn v2-btn-primary" type="submit">Match &amp; Record Observation</button>
            </div>
          </form>

          <div className="v2-card">
            <h3 className="v2-card-title">Matched Price Comparisons</h3>
            {comparisons.length === 0 ? (
              <div className="v2-empty">No matched competitor observations yet.</div>
            ) : (
              <div className="v2-table-wrap">
                <table className="v2-table">
                  <thead><tr><th>Product</th><th>Competitor</th><th>Match</th><th>Your Price</th><th>Comp Price</th><th>Gap</th></tr></thead>
                  <tbody>
                    {comparisons.map((m) => (
                      <tr key={m.id}>
                        <td>{m.local_product_name}<div style={{ fontSize: 10, color: "#7f8aa0" }}>{m.local_sku}</div></td>
                        <td>{m.competitor_name}</td>
                        <td><span className={`v2-badge ${m.match_classification}`}>{m.match_classification.replace(/_/g, " ")}</span> ({m.match_score})</td>
                        <td>₹{m.local_price}</td>
                        <td>{m.observed_price ? `₹${m.observed_price}` : "—"}</td>
                        <td>{m.price_difference_pct != null ? `${m.price_difference_pct > 0 ? "+" : ""}${m.price_difference_pct}%` : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
