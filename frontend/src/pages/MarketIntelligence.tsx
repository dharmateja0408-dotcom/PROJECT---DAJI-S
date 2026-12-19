import { useEffect, useMemo, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  AlertTriangle,
  BadgePercent,
  Clock3,
  Database,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../auth/AuthContext";
import {
  getMarketPriceComparison,
  getMarketPriceHistory,
  getMarketPromotions,
  type MarketPriceComparisonItem,
  type MarketPriceComparisonResponse,
  type MarketPriceHistoryResponse,
  type MarketPromotionsResponse,
} from "../lib/marketIntelligence";
import MarketDataManager from "../components/MarketDataManager";
import MarketAdvancedInsights from "../components/MarketAdvancedInsights";
import "./MarketIntelligence.css";

function formatCurrency(value: string | number, currencyCode = "INR"): string {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currencyCode,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currencyCode} ${amount.toFixed(2)}`;
  }
}

function formatDate(value: string | null): string {
  if (!value) return "No verified observation";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function normalizeUnit(value: string): string {
  return value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
}

function errorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (error.response?.status === 401) return "Your session has expired. Please sign in again.";
    if (error.response?.status === 403) return "You do not have permission to view market intelligence.";
    if (error.response?.status === 404) return "The selected business could not be found.";
    if (!error.response) return "Could not connect to the DAJIS backend. Check that the API is running.";
  }
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function statusLabel(item: MarketPriceComparisonItem): string {
  if (item.comparison_status === "no_verified_observation") return "No verified price";
  if (item.comparison_status === "currency_mismatch") return "Currency mismatch";
  if (item.comparison_status === "unit_mismatch") return "Unit mismatch";
  if (item.comparison_status === "local_price_not_positive") return "Local price unavailable";
  if (item.price_position === "competitor_cheaper") return "Competitor cheaper";
  if (item.price_position === "competitor_more_expensive") return "Competitor higher";
  return "Same price";
}

function historyWindowStart(days: number): string {
  return new Date(Date.now() - days * 24 * 60 * 60 * 1000).toISOString();
}

interface PriceChartPoint {
  observedAt: string;
  dateLabel: string;
  price: number;
  promotion: boolean;
}

export default function MarketIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [comparison, setComparison] = useState<MarketPriceComparisonResponse | null>(null);
  const [promotions, setPromotions] = useState<MarketPromotionsResponse | null>(null);
  const [history, setHistory] = useState<MarketPriceHistoryResponse | null>(null);
  const [selectedMappingId, setSelectedMappingId] = useState("");
  const [skuInput, setSkuInput] = useState("");
  const [appliedSku, setAppliedSku] = useState("");
  const [historyDays, setHistoryDays] = useState("90");
  const [loading, setLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [error, setError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);

  useEffect(() => {
    if (!businessId) {
      return;
    }

    const controller = new AbortController();
    async function loadMarketData() {
      setLoading(true);
      setError("");
      setSelectedMappingId("");
      setHistory(null);
      try {
        const [comparisonResult, promotionsResult] = await Promise.all([
          getMarketPriceComparison(
            businessId!,
            { sku: appliedSku || undefined, stale_after_days: 7, limit: 200 },
            controller.signal,
          ),
          getMarketPromotions(businessId!, { limit: 100 }, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setComparison(comparisonResult);
        setPromotions(promotionsResult);
        setSelectedMappingId((current) =>
          comparisonResult.items.some((item) => item.mapping_id === current)
            ? current
            : comparisonResult.items[0]?.mapping_id ?? "",
        );
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(errorMessage(requestError));
          setComparison(null);
          setPromotions(null);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void loadMarketData();
    return () => controller.abort();
  }, [businessId, appliedSku, refreshVersion]);

  useEffect(() => {
    if (!businessId || !selectedMappingId) {
      return;
    }

    const controller = new AbortController();
    async function loadHistory() {
      setHistoryLoading(true);
      setHistoryError("");
      try {
        const days = historyDays === "all" ? undefined : Number(historyDays);
        const filters = days
          ? { observed_from: historyWindowStart(days), observed_to: new Date().toISOString(), limit: 500 }
          : { limit: 500 };
        const result = await getMarketPriceHistory(
          businessId!, selectedMappingId, filters, controller.signal,
        );
        if (!controller.signal.aborted) setHistory(result);
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setHistory(null);
          setHistoryError(errorMessage(requestError));
        }
      } finally {
        if (!controller.signal.aborted) setHistoryLoading(false);
      }
    }
    void loadHistory();
    return () => controller.abort();
  }, [businessId, selectedMappingId, historyDays, refreshVersion]);

  const selectedItem = useMemo(
    () => comparison?.items.find((item) => item.mapping_id === selectedMappingId) ?? null,
    [comparison, selectedMappingId],
  );

  const chartData = useMemo<PriceChartPoint[]>(() => {
    if (!history || !selectedItem) return [];
    return history.observations
      .filter((point) =>
        point.currency_code.toUpperCase() === selectedItem.local_currency_code.toUpperCase()
        && normalizeUnit(point.price_unit) === normalizeUnit(selectedItem.local_price_unit),
      )
      .map((point) => ({
        observedAt: point.observed_at,
        dateLabel: new Date(point.observed_at).toLocaleDateString("en-IN", {
          day: "2-digit", month: "short", year: "2-digit",
        }),
        price: Number(point.observed_price),
        promotion: point.is_promotion,
      }));
  }, [history, selectedItem]);

  function applySkuFilter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAppliedSku(skuInput.trim());
  }

  function clearSkuFilter() {
    setSkuInput("");
    setAppliedSku("");
  }

  if (!activeBusiness) {
    return <section className="market-intel-page"><div className="market-intel-empty">Select a business to view Market Intelligence.</div></section>;
  }

  return (
    <section className="market-intel-page">
      <header className="market-intel-heading">
        <div>
          <div className="market-intel-eyebrow">COMPETITOR & MARKET SIGNALS</div>
          <h1>Market Intelligence</h1>
          <p>Compare your catalogue prices with verified competitor observations and review recorded promotions.</p>
        </div>
        <button
          type="button"
          className="market-intel-refresh"
          onClick={() => setRefreshVersion((value) => value + 1)}
          disabled={loading}
        >
          <RefreshCw size={15} className={loading ? "market-intel-spin" : ""} />
          Refresh data
        </button>
      </header>

      <div className="market-intel-data-note">
        <Database size={16} />
        <span>Verified observations only · Catalogue currency: INR · Units must match exactly · Prices are not converted.</span>
      </div>

      <section className="market-intel-filter-panel">
        <form className="market-intel-filter-form" onSubmit={applySkuFilter}>
          <label htmlFor="market-sku-filter">Filter by local SKU</label>
          <div className="market-intel-search-control">
            <Search size={16} />
            <input
              id="market-sku-filter"
              value={skuInput}
              onChange={(event) => setSkuInput(event.target.value)}
              placeholder="Enter SKU, e.g. COFFEE-250"
              maxLength={100}
            />
          </div>
          <button type="submit" className="market-intel-apply" disabled={loading}>Apply</button>
          <button type="button" className="market-intel-clear" onClick={clearSkuFilter} disabled={loading && !appliedSku}>Clear</button>
        </form>
        {appliedSku && <span className="market-intel-filter-caption">Showing SKU: {appliedSku}</span>}
      </section>

      {error && <div className="market-intel-alert" role="alert"><AlertCircle size={17} />{error}</div>}

      {loading ? (
        <div className="market-intel-loading"><RefreshCw size={19} className="market-intel-spin" />Loading verified market analytics...</div>
      ) : comparison ? (
        <>
          <section className="market-intel-metrics">
            <article className="market-intel-metric-card">
              <span>Active product mappings</span>
              <strong>{comparison.total_mappings.toLocaleString("en-IN")}</strong>
              <small>Competitor-to-catalogue mappings</small>
            </article>
            <article className="market-intel-metric-card">
              <span>Comparable prices</span>
              <strong>{comparison.returned_comparable_count.toLocaleString("en-IN")}</strong>
              <small>Latest verified prices with matching units and INR</small>
            </article>
            <article className="market-intel-metric-card">
              <span>Missing verified prices</span>
              <strong>{comparison.returned_no_verified_observation_count.toLocaleString("en-IN")}</strong>
              <small>Mappings awaiting a verified observation</small>
            </article>
            <article className="market-intel-metric-card">
              <span>Incompatible prices</span>
              <strong>{comparison.returned_incompatible_count.toLocaleString("en-IN")}</strong>
              <small>{comparison.returned_stale_count.toLocaleString("en-IN")} stale observations · older than {comparison.stale_after_days} days</small>
            </article>
          </section>

          <article className="market-intel-panel">
            <div className="market-intel-panel-heading">
              <div><h2>Competitor price comparison</h2><p>Each competitor is compared against the current imported catalogue price for the mapped product.</p></div>
              <span className="market-intel-panel-tag">LATEST VERIFIED</span>
            </div>
            {comparison.items.length === 0 ? (
              <div className="market-intel-empty">No active product mappings were found{appliedSku ? ` for SKU ${appliedSku}` : ""}. Add a competitor and map one of your products, then record a sourced observation.</div>
            ) : (
              <div className="market-intel-table-wrap">
                <table className="market-intel-table">
                  <thead><tr><th>Product</th><th>Competitor</th><th>Your price</th><th>Competitor price</th><th>Difference</th><th>Observation</th><th>Position / status</th><th>History</th></tr></thead>
                  <tbody>
                    {comparison.items.map((item) => (
                      <tr key={item.mapping_id} className={selectedMappingId === item.mapping_id ? "selected" : ""}>
                        <td><strong>{item.product_name}</strong><span>{item.local_sku} · per {item.local_price_unit}</span></td>
                        <td><strong>{item.competitor_name}</strong><span>{item.source_name ?? "Source not available"}</span></td>
                        <td>{formatCurrency(item.local_selling_price, item.local_currency_code)}</td>
                        <td>{item.competitor_price !== null && item.competitor_currency_code
                          ? <>{formatCurrency(item.competitor_price, item.competitor_currency_code)}<span>per {item.competitor_price_unit}</span></>
                          : "—"}</td>
                        <td>{item.price_difference_amount !== null && item.price_difference_percent !== null
                          ? <><strong>{formatCurrency(item.price_difference_amount, item.local_currency_code)}</strong><span>{Number(item.price_difference_percent) > 0 ? "+" : ""}{Number(item.price_difference_percent).toFixed(2)}%</span></>
                          : "—"}</td>
                        <td><span>{formatDate(item.observed_at)}</span>{item.is_stale && <small className="market-intel-stale"><Clock3 size={12} />Stale</small>}{item.is_promotion && <small className="market-intel-promo-tag"><BadgePercent size={12} />Promotion</small>}</td>
                        <td><span className={`market-intel-status ${item.comparison_status === "comparable" ? item.price_position ?? "comparable" : item.comparison_status}`}>{statusLabel(item)}</span>{item.comparison_status === "comparable" && item.is_stale && <small className="market-intel-status-note">Comparable, but stale</small>}</td>
                        <td><button type="button" className="market-intel-history-button" onClick={() => setSelectedMappingId(item.mapping_id)}>{selectedMappingId === item.mapping_id ? "Selected" : "View trend"}</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="market-intel-table-footnote">Counts above describe the returned page. The comparison endpoint returns up to 200 mappings per request.</div>
          </article>

          <section className="market-intel-lower-grid">
            <article className="market-intel-panel market-intel-history-panel">
              <div className="market-intel-panel-heading">
                <div><h2>Historical competitor price</h2><p>{selectedItem ? `${selectedItem.product_name} · ${selectedItem.competitor_name}` : "Select a mapping from the comparison table."}</p></div>
                <select aria-label="Price history period" value={historyDays} onChange={(event) => setHistoryDays(event.target.value)} disabled={!selectedMappingId}>
                  <option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="180">Last 180 days</option><option value="all">All available</option>
                </select>
              </div>
              {historyError ? <div className="market-intel-small-error">{historyError}</div> : historyLoading ? <div className="market-intel-chart-empty"><RefreshCw size={16} className="market-intel-spin" />Loading price history...</div> : chartData.length === 0 ? <div className="market-intel-chart-empty">No compatible verified observations are available for this mapping and period. Incompatible currency or unit observations are excluded.</div> : (
                <div className="market-intel-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid stroke="#283140" strokeDasharray="4 5" vertical={false} />
                      <XAxis dataKey="dateLabel" axisLine={false} tickLine={false} tick={{ fill: "#8993a3", fontSize: 10 }} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "#8993a3", fontSize: 10 }} tickFormatter={(value) => `₹${Number(value).toFixed(0)}`} width={58} />
                      <Tooltip contentStyle={{ background: "#171e29", border: "1px solid #303b4b", borderRadius: 9 }} labelStyle={{ color: "#bac4d2" }} formatter={(value) => [formatCurrency(Number(value ?? 0), selectedItem?.local_currency_code ?? "INR"), "Observed price"]} />
                      <Line type="monotone" dataKey="price" name="Verified price" stroke="#f58a43" strokeWidth={2.5} dot={{ r: 3, fill: "#f58a43" }} activeDot={{ r: 5 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
              {history && <div className="market-intel-chart-caption">{chartData.length} compatible verified points from {history.observations.length} verified observations. Promotion markers are listed in the promotion panel.</div>}
            </article>

            <article className="market-intel-panel market-intel-promotions-panel">
              <div className="market-intel-panel-heading"><div><h2>Recorded competitor promotions</h2><p>Only verified observations marked as promotions.</p></div><BadgePercent size={19} className="market-intel-heading-icon" /></div>
              {!promotions || promotions.items.length === 0 ? (
                <div className="market-intel-small-empty">No verified promotions have been recorded.</div>
              ) : (
                <div className="market-intel-promotions-list">
                  {promotions.items.map((promotion) => (
                    <div className="market-intel-promotion" key={promotion.observation_id}>
                      <div className="market-intel-promotion-icon"><BadgePercent size={17} /></div>
                      <div className="market-intel-promotion-content">
                        <strong>{promotion.promotion_description}</strong>
                        <span>{promotion.product_name} · {promotion.local_sku}</span>
                        <small>{promotion.competitor_name} · {formatDate(promotion.observed_at)}</small>
                        <div className="market-intel-promotion-price">{formatCurrency(promotion.observed_price, promotion.currency_code)} per {promotion.price_unit}</div>
                        {promotion.source_reference_url && <a href={promotion.source_reference_url} target="_blank" rel="noreferrer">View source reference</a>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </article>
          </section>

          <div className="market-intel-footnote">
            <AlertTriangle size={15} />
            Competitor prices are recorded observations, not live market feeds. Stale observations remain visible but are clearly flagged. Comparisons use INR and exact normalized unit matches; no exchange-rate or unit conversion is performed.
          </div>
        </>
      ) : (
        <div className="market-intel-empty">Market analytics could not be loaded.</div>
      )}
      <MarketAdvancedInsights />
      <MarketDataManager />
    </section>
  );
}
