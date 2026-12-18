import { useEffect, useMemo, useState } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  AlertTriangle,
  BrainCircuit,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Database,
  Package,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../auth/AuthContext";
import SalesCoverageManager from "../components/SalesCoverageManager";
import ProductAvailabilityPanel from "../components/ProductAvailabilityPanel";
import {
  getPredictiveForecast,
  getPredictiveReadiness,
  type PredictiveForecast,
  type PredictiveReadiness,
} from "../lib/predictive";
import {
  getSalesSummary,
  type SalesSummary,
} from "../lib/sales";
import "./PredictiveIntelligence.css";

function currency(value: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);
}

function number(value: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);
}

function formatDay(value: string): string {
  const [year, month, day] = value.split("-").map(Number);

  return new Date(year, month - 1, day).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
  });
}

function formatDateTime(value: string): string {
  const parsed = new Date(value);

  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function shiftDate(value: string, offset: number): string {
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));

  date.setUTCDate(date.getUTCDate() + offset);

  return [
    date.getUTCFullYear(),
    String(date.getUTCMonth() + 1).padStart(2, "0"),
    String(date.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

function errorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (error.response?.status === 401) {
      return "Your session has expired. Please sign in again.";
    }

    if (error.response?.status === 403) {
      return "You do not have permission to view predictive intelligence.";
    }

    if (error.response?.status === 404) {
      return "The selected business could not be found.";
    }

    if (!error.response) {
      return "Could not connect to the DAJIS backend. Check that the API is running.";
    }
  }

  return error instanceof Error
    ? error.message
    : "An unexpected error occurred.";
}

function modelLabel(model: string): string {
  if (model === "seasonal_naive_7") {
    return "7-day seasonal baseline";
  }

  if (model === "moving_average_7") {
    return "7-day moving average";
  }

  return model;
}

interface ChartPoint {
  date: string;
  day: string;
  historicalRevenue: number | null;
  forecastRevenue: number | null;
}

export default function PredictiveIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [lookbackDays, setLookbackDays] = useState(90);
  const [horizonDays, setHorizonDays] = useState(7);
  const [refreshVersion, setRefreshVersion] = useState(0);

  const [readiness, setReadiness] =
    useState<PredictiveReadiness | null>(null);
  const [forecast, setForecast] =
    useState<PredictiveForecast | null>(null);
  const [historicalSales, setHistoricalSales] =
    useState<SalesSummary | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [historyWarning, setHistoryWarning] = useState("");

  useEffect(() => {
    if (!businessId) {
      return;
    }

    const controller = new AbortController();

    async function loadPredictiveData() {
      setLoading(true);
      setError("");
      setHistoryWarning("");
      setReadiness(null);
      setForecast(null);
      setHistoricalSales(null);

      try {
        // First assess history and declared sales coverage.
        const readinessResult = await getPredictiveReadiness(
          businessId!,
          lookbackDays,
          controller.signal,
        );

        if (controller.signal.aborted) {
          return;
        }

        setReadiness(readinessResult);

        // Never request or display predictions when readiness fails.
        if (!readinessResult.revenue_forecast_ready) {
          return;
        }

        const forecastResult = await getPredictiveForecast(
          businessId!,
          {
            lookback_days: lookbackDays,
            horizon_days: horizonDays,
            product_limit: 20,
          },
          controller.signal,
        );

        if (controller.signal.aborted) {
          return;
        }

        setForecast(forecastResult);

        // Fetch a short actual-sales window for chart context.
        // Missing dates are shown as zero only because coverage is complete.
        const historyStart = shiftDate(readinessResult.period_end, -13);

        try {
          const salesResult = await getSalesSummary(
            businessId!,
            {
              start_date: historyStart,
              end_date: readinessResult.period_end,
            },
            controller.signal,
          );

          if (!controller.signal.aborted) {
            setHistoricalSales(salesResult);
          }
        } catch {
          if (!controller.signal.aborted) {
            setHistoryWarning(
              "Historical chart context could not be loaded. Forecast results are still available.",
            );
          }
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(errorMessage(requestError));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadPredictiveData();

    return () => controller.abort();
  }, [businessId, lookbackDays, horizonDays, refreshVersion]);

  const chartData = useMemo<ChartPoint[]>(() => {
    if (!readiness) {
      return [];
    }

    const rows: ChartPoint[] = [];
    const historyStart = shiftDate(readiness.period_end, -13);
    const actualMap = new Map<string, number>();

    for (const item of historicalSales?.daily_sales ?? []) {
      actualMap.set(item.sale_date, Number(item.revenue));
    }

    for (let index = 0; index < 14; index += 1) {
      const date = shiftDate(historyStart, index);

      rows.push({
        date,
        day: formatDay(date),
        historicalRevenue: historicalSales
          ? actualMap.get(date) ?? 0
          : null,
        forecastRevenue: null,
      });
    }

    for (const point of forecast?.revenue_forecast?.forecast_points ?? []) {
      rows.push({
        date: point.forecast_date,
        day: formatDay(point.forecast_date),
        historicalRevenue: null,
        forecastRevenue: Number(point.predicted_value),
      });
    }

    return rows;
  }, [readiness, historicalSales, forecast]);

  const forecastMetric = forecast?.revenue_forecast ?? null;

  if (!activeBusiness) {
    return (
      <section className="predictive-page">
        <div className="predictive-empty">
          Select a business to view Predictive Intelligence.
        </div>
      </section>
    );
  }

  return (
    <section className="predictive-page">
      <header className="predictive-heading">
        <div>
          <div className="predictive-eyebrow">
            DATA-DRIVEN FORECASTING
          </div>
          <h1>Predictive Intelligence</h1>
          <p>
            Forecast business revenue and observed product sales using
            historical records from {activeBusiness.name}.
          </p>
        </div>

        <div className="predictive-heading-actions">
          <span className="predictive-data-badge">
            <Database size={14} />
            Backend-linked analytics
          </span>

          <button
            type="button"
            className="predictive-refresh"
            onClick={() => setRefreshVersion((value) => value + 1)}
            disabled={loading}
          >
            <RefreshCw
              size={15}
              className={loading ? "predictive-spin" : ""}
            />
            Refresh
          </button>
        </div>
      </header>


      <ProductAvailabilityPanel
        businessId={activeBusiness.id}
        businessTimezone={activeBusiness.timezone}
        lookbackDays={lookbackDays}
        refreshVersion={refreshVersion}
      />

      <section className="predictive-controls">
        <div className="predictive-control-title">
          <CalendarDays size={17} />
          <strong>Forecast configuration</strong>
          <span>Timezone: {activeBusiness.timezone}</span>
        </div>

        <div className="predictive-control-fields">
          <label>
            <span>Historical data window</span>
            <select
              value={lookbackDays}
              onChange={(event) => setLookbackDays(Number(event.target.value))}
              disabled={loading}
            >
              <option value={28}>28 days</option>
              <option value={56}>56 days</option>
              <option value={84}>84 days</option>
              <option value={90}>90 days</option>
              <option value={180}>180 days</option>
              <option value={365}>365 days</option>
            </select>
          </label>

          <label>
            <span>Forecast horizon</span>
            <select
              value={horizonDays}
              onChange={(event) => setHorizonDays(Number(event.target.value))}
              disabled={loading}
            >
              <option value={7}>Next 7 days</option>
              <option value={14}>Next 14 days</option>
              <option value={28}>Next 28 days</option>
            </select>
          </label>
        </div>
      </section>

      <SalesCoverageManager
        businessId={businessId!}
        businessTimezone={activeBusiness.timezone}
        membershipRole={activeBusiness.membership_role}
        onCoverageChanged={() => setRefreshVersion((value) => value + 1)}
      />

      {error && (
        <div className="predictive-alert predictive-alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="predictive-loading">
          <RefreshCw size={21} className="predictive-spin" />
          <strong>Assessing data readiness...</strong>
          <span>
            Checking declared coverage and historical business records.
          </span>
        </div>
      ) : readiness ? (
        <>
          <section className="predictive-readiness-banner">
            <div className="predictive-readiness-icon">
              {readiness.revenue_forecast_ready ? (
                <CheckCircle2 size={21} />
              ) : (
                <ShieldAlert size={21} />
              )}
            </div>

            <div className="predictive-readiness-copy">
              <strong>
                {readiness.revenue_forecast_ready
                  ? "Revenue forecasting is ready"
                  : "More historical data is required"}
              </strong>
              <span>
                {readiness.sales_coverage.is_complete
                  ? "The selected historical period has complete owner-declared sales coverage."
                  : "Sales coverage is incomplete for the selected historical period."}
              </span>
            </div>

            <span
              className={`predictive-status-pill ${
                readiness.revenue_forecast_ready ? "ready" : "blocked"
              }`}
            >
              {readiness.revenue_forecast_ready ? "READY" : "NOT READY"}
            </span>
          </section>

          <section className="predictive-metrics">
            <article className="predictive-metric-card">
              <div className="predictive-metric-top">
                <span>Historical revenue</span>
                <div className="predictive-metric-icon revenue">
                  <TrendingUp size={18} />
                </div>
              </div>
              <strong>{currency(readiness.historical_revenue)}</strong>
              <small>
                Recorded net revenue · {readiness.lookback_days} days
              </small>
            </article>

            <article className="predictive-metric-card">
              <div className="predictive-metric-top">
                <span>Sales transactions</span>
                <div className="predictive-metric-icon transactions">
                  <Database size={18} />
                </div>
              </div>
              <strong>
                {readiness.sales_transaction_count.toLocaleString("en-IN")}
              </strong>
              <small>
                Across {readiness.sales_days_with_transactions} days with sales
              </small>
            </article>

            <article className="predictive-metric-card">
              <div className="predictive-metric-top">
                <span>Products with sales</span>
                <div className="predictive-metric-icon products">
                  <Package size={18} />
                </div>
              </div>
              <strong>{readiness.products_with_sales}</strong>
              <small>
                From {readiness.catalogue_product_count} catalogue products
              </small>
            </article>

            <article className="predictive-metric-card">
              <div className="predictive-metric-top">
                <span>Sales coverage</span>
                <div className="predictive-metric-icon coverage">
                  <Clock3 size={18} />
                </div>
              </div>
              <strong>
                {readiness.sales_coverage.is_complete
                  ? "Complete"
                  : "Incomplete"}
              </strong>
              <small>
                {readiness.sales_coverage.declarations_used_count} declarations
                used
              </small>
            </article>
          </section>

          <section className="predictive-panel predictive-availability-readiness">
            <div className="predictive-panel-heading">
              <div>
                <h2>Availability evidence in readiness window</h2>
                <p>
                  {formatDay(readiness.period_start)} –{" "}
                  {formatDay(readiness.period_end)} · Same historical period
                  used for predictive readiness.
                </p>
              </div>
              <ShieldAlert size={19} />
            </div>

            <div className="predictive-availability-grid">
              <div className="predictive-availability-stat">
                <span>Evidence coverage</span>
                <strong>
                  {number(readiness.availability_summary.evidence_coverage_percent)}%
                </strong>
              </div>

              <div className="predictive-availability-stat">
                <span>Complete observations</span>
                <strong>
                  {number(readiness.availability_summary.complete_observation_coverage_percent)}%
                </strong>
              </div>

              <div className="predictive-availability-stat">
                <span>Observed availability</span>
                <strong>
                  {readiness.availability_summary.observed_availability_percent === null
                    ? "N/A"
                    : `${number(readiness.availability_summary.observed_availability_percent)}%`}
                </strong>
              </div>

              <div className="predictive-availability-stat stockout">
                <span>Confirmed full stockouts</span>
                <strong>
                  {number(readiness.availability_summary.full_stockout_product_days)}
                </strong>
              </div>

              <div className="predictive-availability-stat stockout">
                <span>Confirmed partial stockouts</span>
                <strong>
                  {number(readiness.availability_summary.partial_stockout_product_days)}
                </strong>
              </div>

              <div className="predictive-availability-stat partial">
                <span>Partial observations</span>
                <strong>
                  {number(readiness.availability_summary.partial_observation_product_days)}
                </strong>
              </div>

              <div className="predictive-availability-stat unknown">
                <span>Unknown product dates</span>
                <strong>
                  {number(readiness.availability_summary.unknown_product_days)}
                </strong>
              </div>
            </div>

            <p className="predictive-availability-note">
              {readiness.availability_summary.evidence_product_days === 0
                ? "No daily product availability evidence was recorded in this readiness window. Availability remains unknown."
                : `${number(readiness.availability_summary.evidence_product_days)} product-calendar dates have evidence. ${number(readiness.availability_summary.complete_observation_product_days)} have complete observations. Partial observations are not treated as confirmed full-day stockouts.`}
            </p>
          </section>

          {!readiness.revenue_forecast_ready && (
            <section className="predictive-panel predictive-blockers">
              <div className="predictive-panel-heading">
                <div>
                  <h2>Readiness requirements</h2>
                  <p>Resolve these items before revenue forecasting can run.</p>
                </div>
                <AlertTriangle size={19} />
              </div>

              {readiness.blockers.length > 0 ? (
                <ul>
                  {readiness.blockers.map((blocker, index) => (
                    <li key={`${index}-${blocker}`}>{blocker}</li>
                  ))}
                </ul>
              ) : (
                <p className="predictive-no-items">
                  No specific blocker details were returned.
                </p>
              )}

              {readiness.sales_coverage.missing_ranges.length > 0 && (
                <div className="predictive-missing-ranges">
                  <strong>Missing declared coverage ranges</strong>
                  {readiness.sales_coverage.missing_ranges.map((range) => (
                    <span key={`${range.start_date}-${range.end_date}`}>
                      {formatDay(range.start_date)} – {formatDay(range.end_date)}
                    </span>
                  ))}
                </div>
              )}
            </section>
          )}

          {readiness.warnings.length > 0 && (
            <section className="predictive-panel predictive-warnings">
              <div className="predictive-panel-heading">
                <div>
                  <h2>Data limitations</h2>
                  <p>Important context for interpreting the results.</p>
                </div>
                <AlertTriangle size={19} />
              </div>

              <ul>
                {readiness.warnings.map((warning, index) => (
                  <li key={`${index}-${warning}`}>{warning}</li>
                ))}
              </ul>
            </section>
          )}

          {readiness.capability_limitations.length > 0 && (
            <section className="predictive-panel predictive-warnings">
              <div className="predictive-panel-heading">
                <div>
                  <h2>Capability limitations</h2>
                  <p>
                    These capabilities are not enabled yet. They do not prevent
                    revenue forecasting from running.
                  </p>
                </div>
                <AlertTriangle size={19} />
              </div>

              <ul>
                {readiness.capability_limitations.map((limitation, index) => (
                  <li key={`${index}-${limitation}`}>{limitation}</li>
                ))}
              </ul>
            </section>
          )}

          {readiness.revenue_forecast_ready && forecast && (
            <>
              {forecast.forecast_status === "ready" && forecastMetric ? (
                <>
                  <section className="predictive-panel">
                    <div className="predictive-panel-heading">
                      <div>
                        <h2>Revenue forecast</h2>
                        <p>
                          Historical revenue and predicted daily revenue.
                          Forecast period: {forecast.horizon_days} days.
                        </p>
                      </div>
                      <span className="predictive-panel-tag">MODEL OUTPUT</span>
                    </div>

                    <div className="predictive-chart-legend">
                      <span>
                        <i className="historical-dot" />
                        Historical revenue
                      </span>
                      <span>
                        <i className="forecast-dot" />
                        Forecast revenue
                      </span>
                    </div>

                    <div className="predictive-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={chartData}
                          margin={{ top: 10, right: 14, left: 8, bottom: 5 }}
                        >
                          <CartesianGrid
                            stroke="#252b37"
                            strokeDasharray="4 5"
                            vertical={false}
                          />
                          <XAxis
                            dataKey="day"
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: "#858d9c", fontSize: 10 }}
                            minTickGap={15}
                          />
                          <YAxis
                            axisLine={false}
                            tickLine={false}
                            tick={{ fill: "#858d9c", fontSize: 10 }}
                            tickFormatter={(value) =>
                              Number(value) >= 1000
                                ? `₹${(Number(value) / 1000).toFixed(0)}k`
                                : `₹${value}`
                            }
                            width={55}
                          />
                          <Tooltip
                            contentStyle={{
                              background: "#171c27",
                              border: "1px solid #303747",
                              borderRadius: "9px",
                            }}
                            labelStyle={{ color: "#aeb7c6" }}
                            formatter={(value, name) => [
                              currency(Number(value ?? 0)),
                              name === "historicalRevenue"
                                ? "Historical revenue"
                                : "Forecast revenue",
                            ]}
                          />
                          <Legend
                            formatter={(value) =>
                              value === "historicalRevenue"
                                ? "Historical revenue"
                                : "Forecast revenue"
                            }
                          />
                          <Line
                            type="monotone"
                            dataKey="historicalRevenue"
                            name="historicalRevenue"
                            stroke="#7e9fc9"
                            strokeWidth={2.3}
                            dot={{ r: 2.5 }}
                            connectNulls={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="forecastRevenue"
                            name="forecastRevenue"
                            stroke="#f58235"
                            strokeWidth={2.6}
                            strokeDasharray="6 4"
                            dot={{ r: 3, fill: "#f58235" }}
                            connectNulls={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>

                    {historyWarning && (
                      <p className="predictive-chart-note">
                        {historyWarning}
                      </p>
                    )}

                    <p className="predictive-chart-note">
                      The historical chart shows the last 14 days of the
                      selected period. The forecast line contains model
                      predictions, not actual transactions.
                    </p>
                  </section>

                  <section className="predictive-evaluation-grid">
                    <article className="predictive-panel">
                      <div className="predictive-panel-heading">
                        <div>
                          <h2>Selected forecasting model</h2>
                          <p>Chosen using historical backtesting.</p>
                        </div>
                        <BrainCircuit size={19} />
                      </div>

                      <div className="predictive-model-name">
                        {modelLabel(forecastMetric.model_name)}
                      </div>

                      <div className="predictive-model-stats">
                        <div>
                          <span>Backtest MAE</span>
                          <strong>
                            {currency(forecastMetric.backtest_mae)}
                          </strong>
                        </div>
                        <div>
                          <span>Backtest WAPE</span>
                          <strong>
                            {forecastMetric.backtest_wape_percent === null
                              ? "N/A"
                              : `${number(forecastMetric.backtest_wape_percent)}%`}
                          </strong>
                        </div>
                      </div>

                      <p className="predictive-footnote">
                        Backtest used {forecastMetric.backtest_days} evaluation
                        days and {forecastMetric.history_days} historical days.
                        Lower error indicates a closer fit to observed sales.
                      </p>
                    </article>

                    <article className="predictive-panel">
                      <div className="predictive-panel-heading">
                        <div>
                          <h2>Model comparison</h2>
                          <p>Backtest metrics for available baselines.</p>
                        </div>
                        <TrendingUp size={19} />
                      </div>

                      <div className="predictive-comparison-list">
                        {Object.entries(forecastMetric.model_comparison).map(
                          ([model, metrics]) => (
                            <div
                              className={`predictive-comparison-row ${
                                model === forecastMetric.model_name
                                  ? "selected"
                                  : ""
                              }`}
                              key={model}
                            >
                              <div>
                                <strong>{modelLabel(model)}</strong>
                                {model === forecastMetric.model_name && (
                                  <span>Selected</span>
                                )}
                              </div>
                              <div>
                                <strong>{currency(metrics.mae)}</strong>
                                <small>MAE</small>
                              </div>
                              <div>
                                <strong>
                                  {metrics.wape_percent === null
                                    ? "N/A"
                                    : `${number(metrics.wape_percent)}%`}
                                </strong>
                                <small>WAPE</small>
                              </div>
                            </div>
                          ),
                        )}
                      </div>
                    </article>
                  </section>

                  <section className="predictive-panel">
                    <div className="predictive-panel-heading">
                      <div>
                        <h2>Observed product-sales forecasts</h2>
                        <p>
                          Predicted units based on recorded historical sales,
                          not unconstrained customer demand.
                        </p>
                      </div>
                      <Package size={19} />
                    </div>

                    {forecast.observed_sales_forecasts.length === 0 ? (
                      <div className="predictive-table-empty">
                        No eligible product sales history was returned.
                      </div>
                    ) : (
                      <div className="predictive-table-wrap">
                        <table className="predictive-table">
                          <thead>
                            <tr>
                              <th>Product</th>
                              <th>SKU</th>
                              <th>Selected model</th>
                              <th className="numeric">
                                Forecast units ({forecast.horizon_days} days)
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {forecast.observed_sales_forecasts.map((item) => {
                              const totalUnits =
                                item.forecast.forecast_points.reduce(
                                  (total, point) =>
                                    total + Number(point.predicted_value),
                                  0,
                                );

                              return (
                                <tr key={item.sku}>
                                  <td>
                                    <strong>{item.product_name}</strong>
                                  </td>
                                  <td>{item.sku}</td>
                                  <td>
                                    {modelLabel(item.forecast.model_name)}
                                  </td>
                                  <td className="numeric">
                                    <strong>{number(totalUnits)}</strong>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {forecast.product_forecasts_truncated && (
                      <p className="predictive-footnote">
                        The product list is limited to the top 20 products
                        selected by historical sales.
                      </p>
                    )}
                  </section>
                </>
              ) : (
                <section className="predictive-panel">
                  <div className="predictive-table-empty">
                    The backend reports insufficient data for this forecast.
                    No predictions are displayed.
                  </div>
                </section>
              )}
            </>
          )}

          <section className="predictive-capability-grid">
            <article className="predictive-capability">
              <div className="predictive-capability-icon">
                <TrendingUp size={18} />
              </div>
              <div>
                <strong>Revenue forecasting</strong>
                <span>
                  {readiness.revenue_forecast_ready
                    ? "Available"
                    : "Waiting for sufficient history"}
                </span>
              </div>
              <span
                className={`predictive-capability-status ${
                  readiness.revenue_forecast_ready ? "available" : "unavailable"
                }`}
              >
                {readiness.revenue_forecast_ready ? "READY" : "BLOCKED"}
              </span>
            </article>

            <article className="predictive-capability">
              <div className="predictive-capability-icon">
                <Package size={18} />
              </div>
              <div>
                <strong>Observed product-sales forecasting</strong>
                <span>
                  {readiness.observed_product_sales_forecast_ready
                    ? "Available"
                    : "Waiting for product sales history"}
                </span>
              </div>
              <span
                className={`predictive-capability-status ${
                  readiness.observed_product_sales_forecast_ready
                    ? "available"
                    : "unavailable"
                }`}
              >
                {readiness.observed_product_sales_forecast_ready
                  ? "READY"
                  : "BLOCKED"}
              </span>
            </article>

            <article className="predictive-capability">
              <div className="predictive-capability-icon">
                <ShieldAlert size={18} />
              </div>
              <div>
                <strong>Stockout-adjusted demand</strong>
                <span>
                  {readiness.availability_summary.evidence_product_days > 0
                    ? "Availability evidence is recorded; the demand-correction methodology still requires validation."
                    : "Daily product availability evidence has not been recorded in this period."}
                </span>
              </div>
              <span className="predictive-capability-status unavailable">
                {readiness.stockout_adjusted_demand_ready
                  ? "READY"
                  : "NOT ENABLED"}
              </span>
            </article>

            <article className="predictive-capability">
              <div className="predictive-capability-icon">
                <AlertTriangle size={18} />
              </div>
              <div>
                <strong>Reorder recommendations</strong>
                <span>
                  Requires validated demand correction, current inventory,
                  reorder levels, and supplier lead-time inputs.
                </span>
              </div>
              <span className="predictive-capability-status unavailable">
                {readiness.reorder_recommendations_ready
                  ? "READY"
                  : "NOT ENABLED"}
              </span>
            </article>
          </section>

          <div className="predictive-audit-note">
            <AlertCircle size={17} />
            <p>
              Sales coverage is an owner/manager declaration, not independent
              verification of point-of-sale completeness. Historical sales can
              understate demand during stockouts. Availability observations
              improve visibility but do not independently establish
              unconstrained customer demand. Product forecasts therefore
              describe observed sales only. Stockout-adjusted demand and reorder
              recommendations remain disabled until the demand-correction
              methodology and planning inputs are validated.
            </p>
          </div>

          <p className="predictive-generated">
            Readiness evaluated: {formatDateTime(readiness.evaluated_at)}
            {forecast?.generated_at
              ? ` · Forecast generated: ${formatDateTime(forecast.generated_at)}`
              : ""}
          </p>
        </>
      ) : (
        <div className="predictive-empty">
          Predictive readiness could not be loaded.
        </div>
      )}
    </section>
  );
}
