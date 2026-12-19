import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  BarChart3,
  CalendarRange,
  RefreshCw,
  ShieldCheck,
  Tags,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  getMarketAdvancedInsights,
  type MarketAdvancedInsights as MarketAdvancedInsightsData,
  type MarketPositionSignal,
} from "../lib/marketAdvanced";
import "./MarketAdvancedInsights.css";

function money(value: string | number | null): string {
  if (value === null) return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(amount);
}

function percent(value: string | number | null): string {
  if (value === null) return "—";
  const amount = Number(value);
  return Number.isFinite(amount) ? `${amount.toFixed(2)}%` : "—";
}

function dateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function errorText(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (error.response?.status === 401) return "Your session has expired. Please sign in again.";
    if (error.response?.status === 403) return "You do not have permission to view market insights.";
    if (error.response?.status === 404) return "The selected business could not be found.";
    if (!error.response) return "Could not connect to the DAJIS backend.";
  }
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function signalLabel(signal: MarketPositionSignal): string {
  switch (signal) {
    case "local_price_below_competitor_median": return "Below competitor median";
    case "local_price_above_competitor_median": return "Above competitor median";
    case "price_parity_with_competitor_median": return "At competitor median";
    default: return "Insufficient competitor coverage";
  }
}

export default function MarketAdvancedInsights() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [windowDays, setWindowDays] = useState(90);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [data, setData] = useState<MarketAdvancedInsightsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!businessId) return;
    const controller = new AbortController();
    async function load() {
      setLoading(true);
      setError("");
      try {
        const result = await getMarketAdvancedInsights(
          businessId!, windowDays, controller.signal,
        );
        if (!controller.signal.aborted) setData(result);
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setData(null);
          setError(errorText(requestError));
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    return () => controller.abort();
  }, [businessId, windowDays, refreshVersion]);

  if (!activeBusiness) {
    return <section className="market-advanced"><div className="market-advanced-empty">Select a business to view advanced market insights.</div></section>;
  }

  const coverage = data?.coverage;
  return (
    <section className="market-advanced">
      <header className="market-advanced-heading">
        <div>
          <div className="market-advanced-eyebrow">M7.4 · EVIDENCE-BASED SIGNALS</div>
          <h2>Advanced market insights</h2>
          <p>Review competitor price movements, recorded promotion patterns and product-level market position from verified observations.</p>
        </div>
        <div className="market-advanced-actions">
          <label>
            <CalendarRange size={15} />
            <select value={windowDays} onChange={(event) => setWindowDays(Number(event.target.value))} disabled={loading}>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
              <option value={180}>Last 180 days</option>
              <option value={365}>Last 365 days</option>
            </select>
          </label>
          <button type="button" onClick={() => setRefreshVersion((value) => value + 1)} disabled={loading}>
            <RefreshCw size={14} className={loading ? "market-advanced-spin" : ""} /> Refresh
          </button>
        </div>
      </header>

      {error && <div className="market-advanced-alert" role="alert"><AlertCircle size={17} />{error}</div>}
      {loading && <div className="market-advanced-loading"><RefreshCw size={18} className="market-advanced-spin" /> Calculating market signals from verified records…</div>}

      {!loading && data && coverage && (
        <>
          <div className="market-advanced-metrics">
            <article><span>Verified mapping coverage</span><strong>{percent(coverage.verified_mapping_coverage_percent)}</strong><small>{coverage.mappings_with_verified_observation} of {coverage.analyzed_active_mappings} analyzed mappings have verified evidence</small></article>
            <article><span>Current comparable coverage</span><strong>{percent(coverage.current_comparable_mapping_coverage_percent)}</strong><small>{coverage.mappings_with_current_comparable_price} mappings have fresh, compatible prices</small></article>
            <article><span>Stale latest prices</span><strong>{coverage.mappings_with_stale_latest_price.toLocaleString("en-IN")}</strong><small>Latest verified observation older than {data.stale_after_days} days</small></article>
            <article><span>Incompatible latest prices</span><strong>{coverage.mappings_with_incompatible_latest_price.toLocaleString("en-IN")}</strong><small>Currency, unit or local catalogue price mismatch</small></article>
          </div>

          {(coverage.mappings_truncated || data.observations_truncated) && (
            <div className="market-advanced-alert"><AlertTriangle size={16} /> Analysis reached a processing limit. Coverage and signals apply only to the analyzed records; inspect the truncation details before drawing conclusions.</div>
          )}

          <div className="market-advanced-panels">
            <article className="market-advanced-panel">
              <div className="market-advanced-panel-heading"><div><h3>Competitor price movement</h3><p>Verified, compatible observations in the selected period. Volatility is population standard deviation divided by average price.</p></div><TrendingUp size={18} /></div>
              {data.price_movements.length === 0 ? <div className="market-advanced-empty">At least two compatible verified observations per mapping are needed to calculate price movement.</div> : (
                <div className="market-advanced-table-wrap"><table><thead><tr><th>Competitor / product</th><th>Observed range</th><th>Change</th><th>Volatility</th><th>Data freshness</th></tr></thead><tbody>
                  {data.price_movements.map((item) => (
                    <tr key={item.mapping_id}>
                      <td><strong>{item.competitor_name}</strong><span>{item.product_name} · {item.local_sku}</span><small>{item.observation_count} verified observations</small></td>
                      <td>{money(item.first_observed_price)} → {money(item.latest_observed_price)}<small>{dateTime(item.first_observed_at)} to {dateTime(item.latest_observed_at)}</small></td>
                      <td><span className={`market-advanced-direction ${item.price_direction}`}>
                        {item.price_direction === "decreasing" ? <TrendingDown size={13} /> : item.price_direction === "increasing" ? <TrendingUp size={13} /> : <Activity size={13} />}
                        {percent(item.price_change_percent)}
                      </span><small>{money(item.price_change_amount)} absolute change</small></td>
                      <td>{percent(item.volatility_percent)}</td>
                      <td>{item.is_stale ? <span className="market-advanced-stale">Stale</span> : <span className="market-advanced-fresh">Recent</span>}</td>
                    </tr>
                  ))}
                </tbody></table></div>
              )}
            </article>

            <article className="market-advanced-panel">
              <div className="market-advanced-panel-heading"><div><h3>Recorded promotion patterns</h3><p>Share of compatible verified observation records marked as promotions. This is not campaign duration.</p></div><Tags size={18} /></div>
              {data.promotion_patterns.length === 0 ? <div className="market-advanced-empty">No compatible verified promotion observations exist in this period.</div> : (
                <div className="market-advanced-list">
                  {data.promotion_patterns.map((item) => (
                    <div className="market-advanced-list-row" key={item.mapping_id}>
                      <div><strong>{item.competitor_name} · {item.product_name}</strong><span>{item.local_sku} · {item.distinct_promotion_dates} distinct observation dates</span><small>First: {dateTime(item.first_promotion_at)} · Latest: {dateTime(item.latest_promotion_at)}</small></div>
                      <div className="market-advanced-list-value"><strong>{item.promotion_observation_count}</strong><span>{percent(item.promotion_observation_rate_percent)} of {item.verified_observation_count} verified observations</span></div>
                    </div>
                  ))}
                </div>
              )}
            </article>
          </div>

          <article className="market-advanced-panel">
            <div className="market-advanced-panel-heading"><div><h3>Product-level market position</h3><p>Local catalogue price compared with the median of each competitor's latest fresh, compatible verified price. At least two competitors are required.</p></div><BarChart3 size={18} /></div>
            {data.product_opportunities.length === 0 ? <div className="market-advanced-empty">No current comparable competitor prices are available yet.</div> : (
              <div className="market-advanced-table-wrap"><table><thead><tr><th>Product</th><th>Your catalogue price</th><th>Competitor sample</th><th>Competitor median</th><th>Local minus median</th><th>Market signal</th></tr></thead><tbody>
                {data.product_opportunities.map((item) => (
                  <tr key={item.local_sku}>
                    <td><strong>{item.product_name}</strong><span>{item.local_sku} · {item.price_unit}</span></td>
                    <td>{money(item.local_selling_price)}</td>
                    <td>{item.comparable_competitor_count}</td>
                    <td>{money(item.median_competitor_price)}</td>
                    <td>{money(item.local_minus_median_amount)}<small>{percent(item.local_minus_median_percent)}</small></td>
                    <td><span className={`market-advanced-signal ${item.signal}`}>{signalLabel(item.signal)}</span></td>
                  </tr>
                ))}
              </tbody></table></div>
            )}
          </article>

          <article className="market-advanced-coverage">
            <div><ShieldCheck size={17} /><strong>Evidence coverage and limitations</strong></div>
            <div className="market-advanced-coverage-stats">
              <span>Missing verified price: <strong>{coverage.mappings_missing_verified_observation}</strong></span>
              <span>Verified observations in period: <strong>{coverage.verified_observations_in_window}</strong></span>
              <span>Awaiting review in period: <strong>{coverage.unverified_observations_in_window}</strong></span>
              <span>Rejected in period: <strong>{coverage.rejected_observations_in_window}</strong></span>
            </div>
            {data.analysis_notes.map((note) => <p key={note}>{note}</p>)}
            <small>Generated {dateTime(data.generated_at)} · Window starts {dateTime(data.window_start)}</small>
          </article>
        </>
      )}
    </section>
  );
}
