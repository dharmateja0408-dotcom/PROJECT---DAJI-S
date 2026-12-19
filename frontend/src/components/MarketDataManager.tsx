import { useEffect, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  Database,
  Plus,
  RefreshCw,
  Store,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  createMarketCompetitor,
  createMarketMapping,
  createMarketObservation,
  createMarketSource,
  listMarketCompetitors,
  listMarketMappings,
  listMarketObservations,
  listMarketSources,
  verifyMarketObservation,
  type MarketCompetitorRecord,
  type MarketMappingRecord,
  type MarketObservationRecord,
  type MarketSourceRecord,
} from "../lib/marketManagement";
import "./MarketDataManager.css";

function requestError(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (error.response?.status === 401) return "Your session has expired. Please sign in again.";
    if (error.response?.status === 403) return "Your business role does not permit this action.";
    if (error.response?.status === 404) return "The business or a linked market record could not be found.";
    if (error.response?.status === 409) return "A duplicate or conflicting market record already exists.";
    if (!error.response) return "Could not connect to the DAJIS backend.";
  }
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function field(form: HTMLFormElement, name: string): string {
  return String(new FormData(form).get(name) ?? "").trim();
}

export default function MarketDataManager() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const role = activeBusiness?.membership_role;
  const canWriteMarket = role === "owner" || role === "manager" || role === "analyst";
  const canManageSources = role === "owner" || role === "manager";
  const canVerify = canManageSources;

  const [competitors, setCompetitors] = useState<MarketCompetitorRecord[]>([]);
  const [sources, setSources] = useState<MarketSourceRecord[]>([]);
  const [mappings, setMappings] = useState<MarketMappingRecord[]>([]);
  const [observations, setObservations] = useState<MarketObservationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [busyAction, setBusyAction] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!businessId) return;
    const controller = new AbortController();

    async function loadRecords() {
      setLoading(true);
      setLoadError("");
      try {
        const [competitorRows, sourceRows, mappingRows, observationRows] = await Promise.all([
          listMarketCompetitors(businessId!, controller.signal),
          listMarketSources(businessId!, controller.signal),
          listMarketMappings(businessId!, controller.signal),
          listMarketObservations(businessId!, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setCompetitors(competitorRows);
        setSources(sourceRows);
        setMappings(mappingRows);
        setObservations(observationRows);
      } catch (error) {
        if (!controller.signal.aborted) setLoadError(requestError(error));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void loadRecords();
    return () => controller.abort();
  }, [businessId, refreshVersion]);

  async function runAction(key: string, action: () => Promise<unknown>, success: string) {
    setBusyAction(key);
    setActionError("");
    setActionMessage("");
    try {
      await action();
      setActionMessage(success);
      setRefreshVersion((value) => value + 1);
    } catch (error) {
      setActionError(requestError(error));
    } finally {
      setBusyAction("");
    }
  }

  async function submitCompetitor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!businessId) return;
    const form = event.currentTarget;
    const payload = {
      name: field(form, "name"),
      website_url: field(form, "website_url") || undefined,
      city: field(form, "city") || undefined,
      region: field(form, "region") || undefined,
      country_code: (field(form, "country_code") || "IN").toUpperCase(),
      notes: field(form, "notes") || undefined,
    };
    await runAction("competitor", async () => {
      await createMarketCompetitor(businessId, payload);
      form.reset();
    }, "Competitor registered.");
  }

  async function submitSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!businessId) return;
    const form = event.currentTarget;
    const payload = {
      name: field(form, "name"),
      source_type: field(form, "source_type") as "manual" | "csv_upload" | "public_api" | "licensed_feed" | "internal_reference",
      source_url: field(form, "source_url") || undefined,
      terms_url: field(form, "terms_url") || undefined,
      attribution_text: field(form, "attribution_text") || undefined,
      notes: field(form, "notes") || undefined,
    };
    await runAction("source", async () => {
      await createMarketSource(businessId, payload);
      form.reset();
    }, "Data source registered.");
  }

  async function submitMapping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!businessId) return;
    const form = event.currentTarget;
    const payload = {
      competitor_id: field(form, "competitor_id"),
      local_sku: field(form, "local_sku"),
      competitor_sku: field(form, "competitor_sku"),
      competitor_product_name: field(form, "competitor_product_name"),
      match_method: field(form, "match_method") as "manual" | "exact_sku" | "barcode" | "normalized_name",
      notes: field(form, "notes") || undefined,
    };
    await runAction("mapping", async () => {
      await createMarketMapping(businessId, payload);
      form.reset();
    }, "Competitor product mapping created.");
  }

  async function submitObservation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!businessId) return;
    const form = event.currentTarget;
    const observedLocal = field(form, "observed_at");
    const observedDate = new Date(observedLocal);
    if (!observedLocal || Number.isNaN(observedDate.getTime())) {
      setActionError("Enter a valid observation date and time.");
      return;
    }
    const isPromotion = new FormData(form).get("is_promotion") === "on";
    const payload = {
      mapping_id: field(form, "mapping_id"),
      source_id: field(form, "source_id"),
      observed_at: observedDate.toISOString(),
      observed_price: field(form, "observed_price"),
      currency_code: (field(form, "currency_code") || "INR").toUpperCase(),
      price_unit: field(form, "price_unit"),
      is_promotion: isPromotion,
      promotion_description: field(form, "promotion_description") || undefined,
      source_reference_url: field(form, "source_reference_url") || undefined,
      notes: field(form, "notes") || undefined,
    };
    await runAction("observation", async () => {
      await createMarketObservation(businessId, payload);
      form.reset();
    }, "Observation recorded as unverified. A manager or owner must review it.");
  }

  async function reviewObservation(
    observation: MarketObservationRecord,
    status: "verified" | "rejected",
  ) {
    if (!businessId) return;
    const note = (reviewNotes[observation.id] ?? "").trim();
    if (status === "rejected" && !note) {
      setActionError("A verification note is required when rejecting an observation.");
      return;
    }
    await runAction(
      `review-${observation.id}`,
      () => verifyMarketObservation(businessId, observation.id, status, note || undefined),
      status === "verified" ? "Observation verified." : "Observation rejected.",
    );
  }

  if (!activeBusiness) {
    return <section className="market-manage"><div className="market-manage-empty">Select a business to manage market records.</div></section>;
  }

  const competitorName = (id: string) => competitors.find((item) => item.id === id)?.name ?? "Unknown competitor";
  const sourceName = (id: string) => sources.find((item) => item.id === id)?.name ?? "Unknown source";
  const mappingLabel = (mapping: MarketMappingRecord) => `${mapping.local_sku} · ${competitorName(mapping.competitor_id)} · ${mapping.competitor_product_name}`;
  const pendingObservations = observations.filter((item) => item.verification_status === "unverified");

  return (
    <section className="market-manage" aria-labelledby="market-manage-title">
      <header className="market-manage-heading">
        <div>
          <div className="market-manage-eyebrow">MARKET DATA WORKSPACE</div>
          <h2 id="market-manage-title">Manage competitors and observations</h2>
          <p>Register competitors and data sources, map their products to your catalogue, then record sourced observations for review.</p>
        </div>
        <button type="button" className="market-manage-refresh" onClick={() => setRefreshVersion((value) => value + 1)} disabled={loading || Boolean(busyAction)}>
          <RefreshCw size={15} /> Refresh records
        </button>
      </header>

      <div className="market-manage-notice">
        <Database size={16} />
        <span>Recording an observation does not make it verified. Only owners and managers can verify or reject observations. DAJIS does not fetch competitor prices automatically.</span>
      </div>

      {loadError && <div className="market-manage-alert" role="alert"><AlertCircle size={17} />{loadError}</div>}
      {actionError && <div className="market-manage-alert" role="alert"><AlertCircle size={17} />{actionError}</div>}
      {actionMessage && <div className="market-manage-success" role="status"><CheckCircle2 size={17} />{actionMessage}</div>}

      <section className="market-manage-counts" aria-label="Market data record counts">
        <article><span>Competitors</span><strong>{competitors.length}</strong></article>
        <article><span>Active sources</span><strong>{sources.length}</strong></article>
        <article><span>Product mappings</span><strong>{mappings.length}</strong></article>
        <article><span>Awaiting review</span><strong>{pendingObservations.length}</strong></article>
      </section>

      {loading ? (
        <div className="market-manage-loading"><RefreshCw size={17} className="market-manage-spin" /> Loading market records...</div>
      ) : (
        <>
          <div className="market-manage-grid">
            <details className="market-manage-card" open>
              <summary><Store size={17} /><span>Competitor registry</span><b>{competitors.length}</b></summary>
              {canWriteMarket ? (
                <form className="market-manage-form" onSubmit={submitCompetitor}>
                  <label>Competitor name<input name="name" required maxLength={150} placeholder="Neighbourhood Mart" /></label>
                  <div className="market-manage-form-row">
                    <label>City<input name="city" maxLength={120} placeholder="Hyderabad" /></label>
                    <label>Region / state<input name="region" maxLength={120} placeholder="Telangana" /></label>
                  </div>
                  <div className="market-manage-form-row">
                    <label>Country code<input name="country_code" defaultValue="IN" required minLength={2} maxLength={2} pattern="[A-Za-z]{2}" /></label>
                    <label>Website<input name="website_url" type="url" placeholder="https://example.com" /></label>
                  </div>
                  <label>Notes<textarea name="notes" maxLength={500} rows={2} placeholder="Location, branch or context" /></label>
                  <button className="market-manage-primary" type="submit" disabled={Boolean(busyAction)}><Plus size={15} /> Register competitor</button>
                </form>
              ) : <p className="market-manage-readonly">Your role can view competitors but cannot register them.</p>}
              {competitors.length > 0 && <div className="market-manage-record-list">{competitors.map((item) => <div className="market-manage-record" key={item.id}><div><strong>{item.name}</strong><span>{[item.city, item.region, item.country_code].filter(Boolean).join(" · ")}</span></div>{item.website_url && <a href={item.website_url} target="_blank" rel="noreferrer">Website</a>}</div>)}</div>}
              {competitors.length === 0 && <p className="market-manage-empty-inline">No competitors registered yet.</p>}
            </details>

            <details className="market-manage-card" open>
              <summary><Database size={17} /><span>Data source registry</span><b>{sources.length}</b></summary>
              {canManageSources ? (
                <form className="market-manage-form" onSubmit={submitSource}>
                  <label>Source name<input name="name" required maxLength={150} placeholder="Manual shelf-price check" /></label>
                  <label>Source type<select name="source_type" defaultValue="manual"><option value="manual">Manual observation</option><option value="csv_upload">CSV upload</option><option value="public_api">Public API</option><option value="licensed_feed">Licensed feed</option><option value="internal_reference">Internal reference</option></select></label>
                  <label>Source URL<input name="source_url" type="url" placeholder="https://..." /></label>
                  <label>Terms / licence URL<input name="terms_url" type="url" placeholder="https://..." /></label>
                  <label>Attribution text<textarea name="attribution_text" maxLength={500} rows={2} placeholder="Required attribution wording, where applicable" /></label>
                  <label>Notes<textarea name="notes" maxLength={500} rows={2} placeholder="Collection method or usage limits" /></label>
                  <button className="market-manage-primary" type="submit" disabled={Boolean(busyAction)}><Plus size={15} /> Register source</button>
                </form>
              ) : <p className="market-manage-readonly">Only owners and managers can register data sources.</p>}
              {sources.length > 0 && <div className="market-manage-record-list">{sources.map((item) => <div className="market-manage-record" key={item.id}><div><strong>{item.name}</strong><span>{item.source_type.replaceAll("_", " ")}{item.attribution_text ? ` · ${item.attribution_text}` : ""}</span></div>{item.source_url && <a href={item.source_url} target="_blank" rel="noreferrer">Source</a>}</div>)}</div>}
              {sources.length === 0 && <p className="market-manage-empty-inline">No active sources registered yet.</p>}
            </details>
          </div>

          <details className="market-manage-card" open>
            <summary><ClipboardCheck size={17} /><span>Competitor product mapping</span><b>{mappings.length}</b></summary>
            {canWriteMarket ? (
              <form className="market-manage-form market-manage-mapping-form" onSubmit={submitMapping}>
                <div className="market-manage-form-row market-manage-four-col">
                  <label>Competitor<select name="competitor_id" required defaultValue=""><option value="" disabled>Select competitor</option>{competitors.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                  <label>Your catalogue SKU<input name="local_sku" required maxLength={100} placeholder="LOCAL-COFFEE-250" /></label>
                  <label>Competitor SKU<input name="competitor_sku" required maxLength={120} placeholder="STORE-COFFEE-250" /></label>
                  <label>Match method<select name="match_method" defaultValue="manual"><option value="manual">Manual</option><option value="exact_sku">Exact SKU</option><option value="barcode">Barcode</option><option value="normalized_name">Normalized name</option></select></label>
                </div>
                <div className="market-manage-form-row">
                  <label className="market-manage-grow">Competitor product name<input name="competitor_product_name" required maxLength={255} placeholder="Ground coffee 250 g" /></label>
                  <label className="market-manage-grow">Notes<input name="notes" maxLength={500} placeholder="Pack size, brand or matching context" /></label>
                </div>
                <p className="market-manage-help">Enter an SKU that already exists in your imported DAJIS product catalogue. The backend validates that the product belongs to this business.</p>
                <button className="market-manage-primary" type="submit" disabled={Boolean(busyAction) || competitors.length === 0}><Plus size={15} /> Create product mapping</button>
              </form>
            ) : <p className="market-manage-readonly">Your role can view mappings but cannot create them.</p>}
            {mappings.length > 0 ? <div className="market-manage-table-wrap"><table className="market-manage-table"><thead><tr><th>Your SKU</th><th>Competitor</th><th>Competitor product</th><th>Competitor SKU</th><th>Match</th></tr></thead><tbody>{mappings.map((item) => <tr key={item.id}><td><strong>{item.local_sku}</strong></td><td>{competitorName(item.competitor_id)}</td><td>{item.competitor_product_name}</td><td>{item.competitor_sku}</td><td>{item.match_method.replaceAll("_", " ")}</td></tr>)}</tbody></table></div> : <p className="market-manage-empty-inline">No mappings created yet. Register a competitor and map one of your catalogue SKUs.</p>}
          </details>

          <details className="market-manage-card" open>
            <summary><Plus size={17} /><span>Record a market observation</span><b>New</b></summary>
            {canWriteMarket ? (
              <form className="market-manage-form" onSubmit={submitObservation}>
                <div className="market-manage-form-row market-manage-four-col">
                  <label className="market-manage-grow">Mapped product<select name="mapping_id" required defaultValue=""><option value="" disabled>Select competitor mapping</option>{mappings.map((item) => <option key={item.id} value={item.id}>{mappingLabel(item)}</option>)}</select></label>
                  <label>Data source<select name="source_id" required defaultValue=""><option value="" disabled>Select source</option>{sources.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                  <label>Observed date &amp; time<input name="observed_at" type="datetime-local" required /></label>
                  <label>Observed price<input name="observed_price" type="number" min="0.01" step="0.01" required placeholder="199.00" /></label>
                </div>
                <div className="market-manage-form-row market-manage-four-col">
                  <label>Currency code<input name="currency_code" defaultValue="INR" required minLength={3} maxLength={3} pattern="[A-Za-z]{3}" /></label>
                  <label>Price unit<input name="price_unit" required maxLength={30} placeholder="each, 1 kg, 250 g pack" /></label>
                  <label className="market-manage-grow">Source reference URL<input name="source_reference_url" type="url" placeholder="https://..." /></label>
                </div>
                <label className="market-manage-checkbox"><input name="is_promotion" type="checkbox" /> This observed price is part of a promotion</label>
                <label>Promotion description<textarea name="promotion_description" maxLength={500} rows={2} placeholder="Required when promotion is selected" /></label>
                <label>Observation notes<textarea name="notes" maxLength={500} rows={2} placeholder="Shelf label, branch, collection context or limitations" /></label>
                <p className="market-manage-help">The observation is stored as unverified. Use the actual observed time and retain a source reference or collection note. Promotion descriptions are required for promotion records.</p>
                <button className="market-manage-primary" type="submit" disabled={Boolean(busyAction) || mappings.length === 0 || sources.length === 0}><Plus size={15} /> Record unverified observation</button>
              </form>
            ) : <p className="market-manage-readonly">Your role can view observations but cannot record new ones.</p>}
          </details>

          <details className="market-manage-card" open>
            <summary><ClipboardCheck size={17} /><span>Observation review queue</span><b>{pendingObservations.length} pending</b></summary>
            {observations.length === 0 ? <p className="market-manage-empty-inline">No observations have been recorded yet.</p> : (
              <div className="market-manage-table-wrap"><table className="market-manage-table"><thead><tr><th>Product / competitor</th><th>Observed price</th><th>Observed at</th><th>Source</th><th>Status</th><th>Review</th></tr></thead><tbody>
                {observations.map((item: MarketObservationRecord) => {
                  const mapping = mappings.find((entry) => entry.id === item.mapping_id);
                  return <tr key={item.id}>
                    <td><strong>{mapping?.local_sku ?? "Unknown SKU"}</strong><span>{competitorName(item.competitor_id)}</span></td>
                    <td><strong>{item.currency_code} {Number(item.observed_price).toLocaleString("en-IN", { maximumFractionDigits: 2 })}</strong><span>per {item.price_unit}</span></td>
                    <td>{formatDate(item.observed_at)}</td>
                    <td>{sourceName(item.source_id)}{item.source_reference_url && <a className="market-manage-source-link" href={item.source_reference_url} target="_blank" rel="noreferrer">Open reference</a>}</td>
                    <td><span className={`market-manage-status ${item.verification_status}`}>{item.verification_status}</span>{item.verified_at && <small>{formatDate(item.verified_at)}</small>}</td>
                    <td>{item.verification_status === "unverified" && canVerify ? <div className="market-manage-review"><input aria-label={`Review note for ${item.id}`} value={reviewNotes[item.id] ?? ""} onChange={(event) => setReviewNotes((current) => ({ ...current, [item.id]: event.target.value }))} placeholder="Rejection note if needed" maxLength={500} /><div><button type="button" className="market-manage-verify" disabled={Boolean(busyAction)} onClick={() => void reviewObservation(item, "verified")}>Verify</button><button type="button" className="market-manage-reject" disabled={Boolean(busyAction)} onClick={() => void reviewObservation(item, "rejected")}>Reject</button></div></div> : item.verification_status === "unverified" ? <span className="market-manage-readonly">Awaiting owner / manager</span> : <span className="market-manage-review-note">{item.verification_note ?? "—"}</span>}</td>
                  </tr>;
                })}
              </tbody></table></div>
            )}
            <p className="market-manage-help">Showing the latest 100 observations. Verification is final; verified or rejected observations cannot be changed through this interface.</p>
          </details>
        </>
      )}
    </section>
  );
}
