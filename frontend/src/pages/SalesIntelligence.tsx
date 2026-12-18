import { useEffect, useMemo, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import {
  Activity,
  AlertCircle,
  CalendarDays,
  Package,
  RefreshCw,
  ShoppingCart,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../auth/AuthContext";
import {
  getSalesSummary,
  type SalesSummary,
} from "../lib/sales";
import "./SalesIntelligence.css";

function currency(value: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);
}

function quantity(value: string | number): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 3,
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

function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (error.response?.status === 401) {
      return "Your session has expired. Please sign in again.";
    }

    if (error.response?.status === 403) {
      return "You do not have permission to view this business's sales.";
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

export default function SalesIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [appliedStartDate, setAppliedStartDate] = useState("");
  const [appliedEndDate, setAppliedEndDate] = useState("");
  const [filterError, setFilterError] = useState("");

  useEffect(() => {
    if (!businessId) {
      setSummary(null);
      setLoading(false);
      return;
    }

    const controller = new AbortController();

    async function loadSales() {
      setLoading(true);
      setError("");

      try {
        const result = await getSalesSummary(
          businessId!,
          {
            start_date: appliedStartDate || undefined,
            end_date: appliedEndDate || undefined,
          },
          controller.signal,
        );

        if (!controller.signal.aborted) {
          setSummary(result);
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(getErrorMessage(requestError));
          setSummary(null);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadSales();

    return () => controller.abort();
  }, [businessId, appliedStartDate, appliedEndDate]);

  const chartData = useMemo(
    () =>
      (summary?.daily_sales ?? []).map((item) => ({
        day: formatDay(item.sale_date),
        revenue: Number(item.revenue),
      })),
    [summary],
  );

  function handleFilterSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFilterError("");

    if (startDate && endDate && startDate > endDate) {
      setFilterError("Start date must be on or before end date.");
      return;
    }

    setAppliedStartDate(startDate);
    setAppliedEndDate(endDate);
  }

  function clearFilters() {
    setStartDate("");
    setEndDate("");
    setFilterError("");
    setAppliedStartDate("");
    setAppliedEndDate("");
  }

  if (!activeBusiness) {
    return (
      <section className="sales-intel-page">
        <div className="sales-intel-empty">
          Select a business to view Sales Intelligence.
        </div>
      </section>
    );
  }

  return (
    <section className="sales-intel-page">
      <header className="sales-intel-heading">
        <div>
          <div className="sales-intel-eyebrow">
            BUSINESS PERFORMANCE ANALYTICS
          </div>
          <h1>Sales Intelligence</h1>
          <p>
            Understand revenue, transactions and product performance
            using your imported business records.
          </p>
        </div>

        <div className="sales-intel-data-badge">
          <span />
          Imported business data
        </div>
      </header>

      <section className="sales-intel-filter-panel">
        <div className="sales-intel-filter-title">
          <CalendarDays size={17} />
          <strong>Reporting period</strong>
          <span>Business timezone: {summary?.timezone ?? activeBusiness.timezone}</span>
        </div>

        <form
          className="sales-intel-filter-form"
          onSubmit={handleFilterSubmit}
        >
          <label>
            <span>From date</span>
            <input
              type="date"
              value={startDate}
              max={endDate || undefined}
              onChange={(event) => setStartDate(event.target.value)}
            />
          </label>

          <label>
            <span>To date</span>
            <input
              type="date"
              value={endDate}
              min={startDate || undefined}
              onChange={(event) => setEndDate(event.target.value)}
            />
          </label>

          <button
            type="submit"
            className="sales-intel-apply-button"
            disabled={loading}
          >
            Apply filters
          </button>

          <button
            type="button"
            className="sales-intel-clear-button"
            onClick={clearFilters}
            disabled={loading || (!startDate && !endDate && !appliedStartDate && !appliedEndDate)}
          >
            Clear
          </button>
        </form>

        {filterError && (
          <p className="sales-intel-filter-error" role="alert">
            {filterError}
          </p>
        )}
      </section>

      {error && (
        <div className="sales-intel-alert" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="sales-intel-loading">
          <RefreshCw size={20} className="sales-intel-spin" />
          Loading sales analytics...
        </div>
      ) : summary ? (
        <>
          <section className="sales-intel-metrics">
            <article className="sales-intel-metric-card">
              <div className="sales-intel-metric-top">
                <span>Total revenue</span>
                <div className="sales-intel-metric-icon revenue">
                  <TrendingUp size={19} />
                </div>
              </div>
              <strong>{currency(summary.total_revenue)}</strong>
              <small>Based on recorded net sales amount</small>
            </article>

            <article className="sales-intel-metric-card">
              <div className="sales-intel-metric-top">
                <span>Transactions</span>
                <div className="sales-intel-metric-icon transactions">
                  <ShoppingCart size={19} />
                </div>
              </div>
              <strong>
                {summary.transaction_count.toLocaleString("en-IN")}
              </strong>
              <small>Distinct transaction IDs</small>
            </article>

            <article className="sales-intel-metric-card">
              <div className="sales-intel-metric-top">
                <span>Average order value</span>
                <div className="sales-intel-metric-icon average">
                  <Activity size={19} />
                </div>
              </div>
              <strong>{currency(summary.average_order_value)}</strong>
              <small>Revenue divided by transactions</small>
            </article>

            <article className="sales-intel-metric-card">
              <div className="sales-intel-metric-top">
                <span>Units sold</span>
                <div className="sales-intel-metric-icon units">
                  <Package size={19} />
                </div>
              </div>
              <strong>{quantity(summary.units_sold)}</strong>
              <small>Total quantity across sales lines</small>
            </article>
          </section>

          <section className="sales-intel-main-grid">
            <article className="sales-intel-panel sales-intel-chart-panel">
              <div className="sales-intel-panel-heading">
                <div>
                  <h2>Daily revenue trend</h2>
                  <p>Revenue grouped by business-local date</p>
                </div>
                <span className="sales-intel-panel-tag">REAL DATA</span>
              </div>

              {chartData.length === 0 ? (
                <div className="sales-intel-chart-empty">
                  No sales data is available for this reporting period.
                </div>
              ) : (
                <div className="sales-intel-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData}>
                      <defs>
                        <linearGradient
                          id="salesIntelligenceFill"
                          x1="0"
                          y1="0"
                          x2="0"
                          y2="1"
                        >
                          <stop
                            offset="0%"
                            stopColor="#f58235"
                            stopOpacity={0.28}
                          />
                          <stop
                            offset="100%"
                            stopColor="#f58235"
                            stopOpacity={0}
                          />
                        </linearGradient>
                      </defs>

                      <CartesianGrid
                        stroke="#252b37"
                        strokeDasharray="4 5"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="day"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#858d9c", fontSize: 11 }}
                        dy={10}
                      />

                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#858d9c", fontSize: 11 }}
                        tickFormatter={(value) => {
                          const number = Number(value);
                          return number >= 1000
                            ? `₹${(number / 1000).toFixed(1)}k`
                            : `₹${number}`;
                        }}
                        width={58}
                      />

                      <Tooltip
                        contentStyle={{
                          background: "#171c27",
                          border: "1px solid #303747",
                          borderRadius: "10px",
                        }}
                        labelStyle={{ color: "#aeb7c6" }}
                        formatter={(value) => [
                          currency(Number(value ?? 0)),
                          "Revenue",
                        ]}
                      />

                      <Area
                        type="monotone"
                        dataKey="revenue"
                        stroke="#f58235"
                        strokeWidth={2.5}
                        fill="url(#salesIntelligenceFill)"
                        activeDot={{
                          r: 5,
                          fill: "#f58235",
                          stroke: "#171c27",
                        }}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>

            <article className="sales-intel-panel">
              <div className="sales-intel-panel-heading">
                <div>
                  <h2>Top products</h2>
                  <p>Ranked by recorded sales revenue</p>
                </div>
                <Package size={19} className="sales-intel-heading-icon" />
              </div>

              {summary.top_products.length === 0 ? (
                <div className="sales-intel-small-empty">
                  No product sales found for this period.
                </div>
              ) : (
                <div className="sales-intel-products">
                  {summary.top_products.map((product, index) => (
                    <div className="sales-intel-product" key={product.sku}>
                      <div className="sales-intel-product-rank">
                        {index + 1}
                      </div>
                      <div className="sales-intel-product-info">
                        <strong>{product.product_name}</strong>
                        <span>
                          {product.sku}
                          {product.category ? ` · ${product.category}` : ""}
                        </span>
                        <small>
                          {quantity(product.units_sold)} units sold
                        </small>
                      </div>
                      <strong className="sales-intel-product-revenue">
                        {currency(product.revenue)}
                      </strong>
                    </div>
                  ))}
                </div>
              )}
            </article>
          </section>

          <article className="sales-intel-panel sales-intel-recent-panel">
            <div className="sales-intel-panel-heading">
              <div>
                <h2>Recent transactions</h2>
                <p>Aggregated transaction totals from imported sales lines</p>
              </div>
              <span className="sales-intel-panel-tag">REAL DATA</span>
            </div>

            {summary.recent_transactions.length === 0 ? (
              <div className="sales-intel-small-empty">
                No transactions are available for this reporting period.
              </div>
            ) : (
              <div className="sales-intel-table-wrap">
                <table className="sales-intel-table">
                  <thead>
                    <tr>
                      <th>Transaction ID</th>
                      <th>Date</th>
                      <th>Line items</th>
                      <th>Units</th>
                      <th className="numeric">Net amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.recent_transactions.map((transaction) => (
                      <tr key={transaction.transaction_id}>
                        <td>
                          <strong>{transaction.transaction_id}</strong>
                        </td>
                        <td>{formatDateTime(transaction.transaction_date)}</td>
                        <td>{transaction.line_items}</td>
                        <td>{quantity(transaction.units_sold)}</td>
                        <td className="numeric">
                          <strong>{currency(transaction.amount)}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </article>

          <p className="sales-intel-footnote">
            Analytics are calculated from imported sales records for{" "}
            <strong>{activeBusiness.name}</strong>. Revenue uses recorded
            net amounts. Profit is not estimated because historical cost
            data has not yet been established.
          </p>
        </>
      ) : (
        <div className="sales-intel-empty">
          Sales analytics could not be loaded.
        </div>
      )}
    </section>
  );
}
