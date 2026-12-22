import { useEffect, useState } from "react";
import {
  AlertTriangle,
  FileJson,
  FileSpreadsheet,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  generateBusinessIntelligenceReport,
  type BusinessIntelligenceReport,
  type ReportQualitySource,
} from "../lib/reports";
import "./Reports.css";

const qualityLabels: Record<string, string> = {
  complete: "Complete",
  partial: "Partial",
  limited: "Limited",
  blocked: "Blocked",
  stale: "Stale",
  unknown: "Unknown",
  no_data: "No data",
  no_catalogue: "No catalogue",
  unavailable: "Unavailable",
};

type ReportDataQuality = BusinessIntelligenceReport["context"]["data_quality"];

function qualitySourceEntries(
  quality: ReportDataQuality
): Array<[string, ReportQualitySource]> {
  return [
    ["sales", quality.sales],
    ["inventory", quality.inventory],
    ["customer", quality.customer],
    ["sentiment", quality.sentiment],
    ["availability", quality.availability],
    ["predictive", quality.predictive],
    ["market", quality.market],
  ];
}

function money(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(numeric);
}

function textValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function csvEscape(value: unknown): string {
  const original = textValue(value);
  // Spreadsheet applications may interpret text cells beginning with
  // formula prefixes as executable formulas. Neutralize string values
  // after leading whitespace/control characters before CSV quoting.
  const formulaProbe = original.replace(/^[\s\uFEFF]+/, "");
  const safeText =
    typeof value === "string" && /^[=+\-@]/.test(formulaProbe)
      ? `'${original}`
      : original;
  return /[",\n\r]/.test(safeText)
    ? `"${safeText.replaceAll('"', '""')}"`
    : safeText;
}

function downloadFile(filename: string, content: string, type: string) {
  const blob = new Blob(["\uFEFF", content], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function exportCsv(report: BusinessIntelligenceReport) {
  const rows: unknown[][] = [["Section", "Metric", "Item", "Value", "Notes"]];
  const { context, recommendations } = report;
  const add = (section: string, metric: string, item: unknown, value: unknown, notes: unknown = "") => {
    rows.push([section, metric, item, value, notes]);
  };

  add("Report", "Business", context.business_name, "", "DAJIS business intelligence report");
  add("Report", "Period", `${context.period.start_date} to ${context.period.end_date}`, context.period.lookback_days, `Timezone: ${context.period.timezone}`);
  add("Report", "Generated at", report.generated_at, report.report_version);
  add("Data quality", "Overall status", "", context.data_quality.overall_status);
  for (const [source, quality] of qualitySourceEntries(context.data_quality)) {
    add("Data quality", source, "", quality.status, quality.reasons.join(" | "));
  }

  add("Sales", "Total revenue", "", context.sales.total_revenue);
  add("Sales", "Transactions", "", context.sales.transaction_count);
  add("Sales", "Average order value", "", context.sales.average_order_value);
  add("Sales", "Units sold", "", context.sales.units_sold);
  context.sales.daily_sales.forEach((item) => add("Daily sales", item.sale_date, "", item.revenue, `Line items: ${item.line_count}`));
  context.sales.top_products.forEach((item) => add("Top products", item.sku, item.product_name, item.revenue, `Units: ${item.units_sold}; Category: ${item.category ?? "Unspecified"}`));

  add("Inventory", "Catalogue products with snapshots", "", context.inventory.product_count);
  add("Inventory", "Products without snapshots", "", context.inventory.products_without_snapshot);
  add("Inventory", "Low stock", "", context.inventory.low_stock_count ?? "Unavailable");
  add("Inventory", "Out of stock", "", context.inventory.out_of_stock_count ?? "Unavailable");
  add("Inventory", "Inventory value", "", context.inventory.total_inventory_value ?? "Unavailable");
  context.inventory.products.forEach((item) => add("Inventory product", item.sku, item.product_name, item.quantity_on_hand, `Status: ${item.stock_status}; Snapshot: ${item.snapshot_date}; Reorder level: ${item.reorder_level ?? "Unset"}`));

  add("Customer feedback", "Review count", "", context.customer.total_reviews);
  add("Customer feedback", "Average rating", "", context.customer.average_rating ?? "Not available");
  context.customer.rating_distribution.forEach((item) => add("Rating distribution", `${item.rating} stars`, "", item.review_count, `${item.percentage}%`));
  context.customer.channel_breakdown.forEach((item) => add("Feedback channel", item.channel, "", item.review_count, `Average rating: ${item.average_rating ?? "Not available"}`));

  add("Sentiment", "Analysed reviews", "", context.sentiment.analyzed_reviews);
  add("Sentiment", "Pending reviews", "", context.sentiment.pending_reviews);
  context.sentiment.aspect_summary.forEach((item) => add("Sentiment aspect", textValue(item.aspect), "", textValue(item.mention_count), textValue(item)));
  context.availability.products?.forEach((item) => add("Availability", "Product evidence", item.sku ?? "", textValue(item.full_stockout_days ?? ""), textValue(item)));
  context.market.product_opportunities?.forEach((item) => add("Market insight", "Product opportunity", item.local_sku ?? "", item.signal ?? "", textValue(item)));
  add("Forecast", "Forecast status", "", context.predictive.forecast_status);
  if (context.predictive.revenue_forecast) add("Forecast", "Revenue forecast", "", textValue(context.predictive.revenue_forecast), "Forecast, not guaranteed outcome");
  context.predictive.observed_sales_forecasts.forEach((item) => add("Product forecast", "Observed sales", item.sku ?? "", textValue(item.forecast_total ?? item), textValue(item)));

  recommendations.recommendations.forEach((item) => {
    add("Validated recommendation", item.rule_id, item.title, item.priority, item.summary);
    add("Recommended action", item.rule_id, item.title, item.recommended_action, `Limitations: ${item.limitations.join(" | ")}`);
    item.evidence.forEach((evidence) => add("Recommendation evidence", item.rule_id, item.title, textValue(evidence.observed_value), textValue(evidence)));
  });
  recommendations.validation.warnings.forEach((warning) => add("Validation warning", "", "", warning));

  const csv = rows.map((row) => row.map(csvEscape).join(",")).join("\r\n");
  const safeName = context.business_name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "business";
  downloadFile(`dajis-${safeName}-report-${context.period.end_date}.csv`, csv, "text/csv;charset=utf-8");
}

function exportJson(report: BusinessIntelligenceReport) {
  const safeName = report.context.business_name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "business";
  downloadFile(`dajis-${safeName}-report-${report.context.period.end_date}.json`, JSON.stringify(report, null, 2), "application/json;charset=utf-8");
}

function formatGeneratedAt(value: string): string {
  return new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export default function Reports() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const [lookbackDays, setLookbackDays] = useState(90);
  const [report, setReport] = useState<BusinessIntelligenceReport | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!businessId) {
        setReport(null);
        setIsLoading(false);
        return;
      }
      setIsLoading(true);
      setError(null);
      try {
        const result = await generateBusinessIntelligenceReport(businessId, lookbackDays, 7);
        if (!cancelled) setReport(result);
      } catch (loadError) {
        if (!cancelled) {
          const detail = typeof loadError === "object" && loadError !== null && "response" in loadError
            ? (loadError as { response?: { data?: { detail?: string } } }).response?.data?.detail
            : undefined;
          setError(detail || "The report could not be generated. Check the backend and selected business.");
          setReport(null);
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [businessId, lookbackDays, reloadToken]);

  if (!businessId) {
    return <section className="reports-page panel"><div className="reports-empty"><FileSpreadsheet size={34} /><h1>Select a business</h1><p>Choose an active business to generate its verified DAJIS report.</p></div></section>;
  }

  return (
    <section className="reports-page">
      <header className="reports-header panel">
        <div>
          <span className="eyebrow">BUSINESS INTELLIGENCE</span>
          <h1>Reports</h1>
          <p>Evidence-backed summary of sales, inventory, customer feedback, forecasts, market signals and validated recommendations.</p>
        </div>
        <div className="reports-controls">
          <label htmlFor="report-period">Reporting period</label>
          <select id="report-period" value={lookbackDays} onChange={(event) => setLookbackDays(Number(event.target.value))}>
            <option value={28}>Last 28 days</option>
            <option value={90}>Last 90 days</option>
            <option value={180}>Last 180 days</option>
            <option value={365}>Last 365 days</option>
          </select>
          <button className="reports-refresh" onClick={() => setReloadToken((value) => value + 1)} disabled={isLoading}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
      </header>

      {error && <div className="reports-error"><AlertTriangle size={17} />{error}</div>}
      {isLoading && <div className="reports-loading panel"><RefreshCw className="reports-spin" size={20} /> Generating report from approved analytics…</div>}

      {report && !isLoading && (
        <>
          <div className="reports-meta panel">
            <div><span>Business</span><strong>{report.context.business_name}</strong></div>
            <div><span>Period</span><strong>{report.context.period.start_date} – {report.context.period.end_date}</strong></div>
            <div><span>Generated</span><strong>{formatGeneratedAt(report.generated_at)}</strong></div>
            <div><span>Data quality</span><strong className={`quality-${report.context.data_quality.overall_status}`}>{qualityLabels[report.context.data_quality.overall_status] ?? report.context.data_quality.overall_status}</strong></div>
          </div>

          <div className="reports-actions">
            <button onClick={() => exportCsv(report)}><FileSpreadsheet size={16} /> Export CSV</button>
            <button onClick={() => exportJson(report)}><FileJson size={16} /> Export JSON</button>
          </div>

          <div className="reports-section-heading"><div><span className="eyebrow">EXECUTIVE OVERVIEW</span><h2>Business performance</h2></div><span className="reports-source-note"><ShieldCheck size={14} /> Uses approved DAJIS analytics</span></div>
          <div className="reports-kpis">
            <article className="reports-kpi panel"><span>Total revenue</span><strong>{money(report.context.sales.total_revenue)}</strong><small>{report.context.sales.transaction_count.toLocaleString("en-IN")} recorded transactions</small></article>
            <article className="reports-kpi panel"><span>Average order value</span><strong>{money(report.context.sales.average_order_value)}</strong><small>{report.context.sales.units_sold} units recorded</small></article>
            <article className="reports-kpi panel"><span>Inventory risk</span><strong>{report.context.inventory.inventory_safety?.status === "unverified" ? "Unavailable" : ((report.context.inventory.low_stock_count ?? 0) + (report.context.inventory.out_of_stock_count ?? 0)).toLocaleString("en-IN")}</strong><small>{report.context.inventory.inventory_safety?.status === "unverified" ? "Inventory data not yet verified" : `${report.context.inventory.low_stock_count} low stock · ${report.context.inventory.out_of_stock_count} out of stock`}</small></article>
            <article className="reports-kpi panel"><span>Customer feedback</span><strong>{report.context.customer.total_reviews.toLocaleString("en-IN")}</strong><small>Average rating: {report.context.customer.average_rating ?? "Not available"}</small></article>
          </div>

          <div className="reports-grid">
            <article className="reports-card panel">
              <h3>Data quality by source</h3>
              {qualitySourceEntries(report.context.data_quality).map(([key, source]) => (
                <div className="reports-quality-row" key={key}><div><strong>{key.replaceAll("_", " ")}</strong><small>{source.reasons[0] ?? "No additional details."}</small></div><span className={`quality-${source.status}`}>{qualityLabels[source.status] ?? source.status}</span></div>
              ))}
            </article>
            <article className="reports-card panel">
              <h3>Validated recommendations</h3>
              <div className="reports-recommendation-count">{report.recommendations.recommendation_count}<span>recommendations</span></div>
              <p>Validation: {report.recommendations.validation.status.replaceAll("_", " ")}</p>
              {report.recommendations.recommendations.slice(0, 5).map((item) => (
                <div className="reports-recommendation" key={item.recommendation_id}><span className={`priority-${item.priority}`}>{item.priority}</span><div><strong>{item.title}</strong><small>{item.summary}</small></div></div>
              ))}
              {report.recommendations.recommendation_count === 0 && <p>No validated recommendations for this reporting period.</p>}
            </article>
          </div>

          <div className="reports-grid">
            <article className="reports-card panel">
              <h3>Top products by revenue</h3>
              {report.context.sales.top_products.length ? report.context.sales.top_products.map((item) => (
                <div className="reports-product-row" key={item.sku}><div><strong>{item.product_name}</strong><small>{item.sku} · {item.units_sold} units</small></div><strong>{money(item.revenue)}</strong></div>
              )) : <p>No product sales are recorded for this period.</p>}
            </article>
            <article className="reports-card panel">
              <h3>Forecast readiness</h3>
              <div className={`reports-status-pill quality-${report.context.data_quality.predictive.status}`}>{qualityLabels[report.context.data_quality.predictive.status] ?? report.context.data_quality.predictive.status}</div>
              <p>Revenue forecast: {report.context.predictive.forecast_status.replaceAll("_", " ")}</p>
              <p>Observed product forecasts: {report.context.predictive.observed_sales_forecasts.length}</p>
              {report.context.data_quality.predictive.reasons.map((reason) => <small className="reports-limitation" key={reason}>{reason}</small>)}
            </article>
          </div>

          {report.recommendations.validation.warnings.length > 0 && (
            <article className="reports-card reports-warnings panel"><h3>Report limitations and validation warnings</h3>{report.recommendations.validation.warnings.map((warning) => <p key={warning}><AlertTriangle size={14} />{warning}</p>)}</article>
          )}
          <p className="reports-footer-note">This report distinguishes recorded results, predictive estimates and validated decision rules. It does not independently verify source-system completeness or execute business actions.</p>
        </>
      )}
    </section>
  );
}
