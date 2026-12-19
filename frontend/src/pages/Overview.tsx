import { useEffect, useMemo, useState } from "react";
import { isAxiosError } from "axios";
import {
  Activity,
  AlertCircle,
  ArrowUpRight,
  Brain,
  Lightbulb,
  Package,
  RefreshCw,
  ShoppingCart,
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
import {
  getInventorySummary,
  type InventorySummary,
} from "../lib/inventory";
import "./Overview.css";

interface OverviewData {
  sales: SalesSummary;
  inventory: InventorySummary;
}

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

  if (![year, month, day].every(Number.isFinite)) {
    return value;
  }

  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

function formatDateTime(value: string, timezone: string): string {
  const parsed = new Date(value);

  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  try {
    return new Intl.DateTimeFormat("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: timezone,
    }).format(parsed);
  } catch {
    return value;
  }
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
      return "You do not have permission to view this business overview.";
    }

    if (!error.response) {
      return "Could not connect to the DAJIS backend. Check that the API is running.";
    }
  }

  return error instanceof Error
    ? error.message
    : "An unexpected error occurred while loading the overview.";
}

export default function Overview() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!businessId) {
      return;
    }

    const controller = new AbortController();

    async function loadOverview() {
      setLoading(true);
      setError("");

      try {
        const [sales, inventory] = await Promise.all([
          getSalesSummary(businessId!, {}, controller.signal),
          getInventorySummary(businessId!, 50, controller.signal),
        ]);

        if (!controller.signal.aborted) {
          setData({ sales, inventory });
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setData(null);
          setError(getErrorMessage(requestError));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadOverview();

    return () => controller.abort();
  }, [businessId, refreshKey]);

  const chartData = useMemo(
    () =>
      (data?.sales.daily_sales ?? []).map((item) => ({
        day: formatDay(item.sale_date),
        revenue: Number(item.revenue) || 0,
      })),
    [data],
  );

  const totalRevenue = Number(data?.sales.total_revenue ?? 0) || 0;

  if (!activeBusiness) {
    return (
      <section className="overview-page">
        <div className="overview-empty">
          Select a business to view its overview.
        </div>
      </section>
    );
  }

  if (loading) {
    return (
      <section className="overview-page">
        <div className="overview-loading">
          <RefreshCw size={20} className="overview-spin" />
          Loading business analytics...
        </div>
      </section>
    );
  }

  if (error || !data) {
    return (
      <section className="overview-page">
        <header className="page-heading">
          <div>
            <div className="eyebrow">YOUR BUSINESS AT A GLANCE</div>
            <h1>Business Overview</h1>
            <p>{activeBusiness.name}</p>
          </div>

          <button
            type="button"
            className="overview-refresh-button"
            onClick={() => setRefreshKey((value) => value + 1)}
          >
            <RefreshCw size={15} />
            Retry
          </button>
        </header>

        <div className="overview-alert" role="alert">
          <AlertCircle size={18} />
          <span>{error || "Business analytics could not be loaded."}</span>
        </div>
      </section>
    );
  }

  const { sales, inventory } = data;

  return (
    <section className="overview-page">
      <header className="page-heading">
        <div>
          <div className="eyebrow">YOUR BUSINESS AT A GLANCE</div>
          <h1>Business Overview</h1>
          <p>
            Business performance and operational signals for{" "}
            <strong>{activeBusiness.name}</strong>.
          </p>
        </div>

        <div className="overview-heading-actions">
          <div className="sample-badge">
            <span className="sample-dot" />
            Imported business data
          </div>

          <button
            type="button"
            className="overview-refresh-button"
            onClick={() => setRefreshKey((value) => value + 1)}
          >
            <RefreshCw size={15} />
            Refresh
          </button>
        </div>
      </header>

      <section className="metrics-grid">
        <article className="metric-card">
          <div className="metric-top">
            <span>Total Revenue</span>
            <div className="metric-icon">
              <ShoppingCart size={19} />
            </div>
          </div>
          <div className="metric-value">{currency(sales.total_revenue)}</div>
          <div className="metric-change">
            <span>Recorded net sales amount</span>
          </div>
        </article>

        <article className="metric-card">
          <div className="metric-top">
            <span>Transactions</span>
            <div className="metric-icon">
              <Package size={19} />
            </div>
          </div>
          <div className="metric-value">
            {sales.transaction_count.toLocaleString("en-IN")}
          </div>
          <div className="metric-change">
            <span>Distinct transaction IDs</span>
          </div>
        </article>

        <article className="metric-card">
          <div className="metric-top">
            <span>Average Order Value</span>
            <div className="metric-icon">
              <Activity size={19} />
            </div>
          </div>
          <div className="metric-value">
            {currency(sales.average_order_value)}
          </div>
          <div className="metric-change">
            <span>Revenue divided by transactions</span>
          </div>
        </article>

        <article className="metric-card">
          <div className="metric-top">
            <span>Low-stock Products</span>
            <div className="metric-icon">
              <Brain size={19} />
            </div>
          </div>
          <div className="metric-value">
            {inventory.low_stock_count.toLocaleString("en-IN")}
          </div>
          <div className="metric-change">
            <span>At or below the reorder level</span>
          </div>
        </article>
      </section>

      <section className="dashboard-grid">
        <article className="panel sales-panel">
          <div className="panel-heading">
            <div>
              <h2>Sales Performance</h2>
              <p>Daily revenue from all available recorded sales</p>
            </div>
            <span className="panel-tag">REAL DATA</span>
          </div>

          <div className="chart-summary">
            <div>
              <span className="muted-label">RECORDED REVENUE</span>
              <strong>{currency(sales.total_revenue)}</strong>
            </div>
            <span className="trend-positive">
              <ArrowUpRight size={16} />
              {sales.transaction_count.toLocaleString("en-IN")} transactions
            </span>
          </div>

          {chartData.length > 0 ? (
            <div className="chart-container">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <defs>
                    <linearGradient
                      id="overviewSalesFill"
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
                    tickFormatter={(value) => `₹${Number(value).toLocaleString("en-IN")}`}
                    width={48}
                  />

                  <Tooltip
                    contentStyle={{
                      background: "#171c27",
                      border: "1px solid #303747",
                      borderRadius: "10px",
                    }}
                    labelStyle={{ color: "#aeb7c6" }}
                    formatter={(value) => [
                      currency(Number(value)),
                      "Revenue",
                    ]}
                  />

                  <Area
                    type="monotone"
                    dataKey="revenue"
                    stroke="#f58235"
                    strokeWidth={2.5}
                    fill="url(#overviewSalesFill)"
                    activeDot={{
                      r: 5,
                      fill: "#f58235",
                      stroke: "#171c27",
                    }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="overview-empty">
              No recorded sales are available for this business yet.
            </div>
          )}
        </article>

        <article className="panel category-panel">
          <div className="panel-heading">
            <div>
              <h2>Top Products by Revenue</h2>
              <p>Share of total recorded sales revenue</p>
            </div>
            <span className="panel-tag">REAL DATA</span>
          </div>

          {sales.top_products.length > 0 ? (
            <div className="category-list">
              {sales.top_products.map((product) => {
                const revenue = Number(product.revenue) || 0;
                const share =
                  totalRevenue > 0
                    ? Math.min((revenue / totalRevenue) * 100, 100)
                    : 0;

                return (
                  <div className="category-item" key={product.sku}>
                    <div className="category-details">
                      <span>
                        {product.product_name}
                        <small className="overview-product-sku">
                          {product.sku}
                        </small>
                      </span>
                      <strong>{currency(revenue)}</strong>
                    </div>

                    <div className="progress-track">
                      <div
                        className="progress-fill"
                        style={{ width: `${share}%` }}
                      />
                    </div>

                    <small className="overview-product-meta">
                      {quantity(product.units_sold)} units ·{" "}
                      {share.toFixed(1)}% of recorded revenue
                    </small>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="overview-empty">
              No product sales are available for this business yet.
            </div>
          )}
        </article>
      </section>

      <section className="bottom-grid">
        <article className="panel transactions-panel">
          <div className="panel-heading">
            <div>
              <h2>Recent Transactions</h2>
              <p>Aggregated totals from imported sales lines</p>
            </div>
            <span className="panel-tag">REAL DATA</span>
          </div>

          {sales.recent_transactions.length > 0 ? (
            <div className="transaction-table">
              <div className="table-row table-header">
                <span>TRANSACTION</span>
                <span>DATE</span>
                <span>UNITS</span>
                <span>NET AMOUNT</span>
              </div>

              {sales.recent_transactions.map((transaction) => (
                <div
                  className="table-row"
                  key={transaction.transaction_id}
                >
                  <div className="transaction-name">
                    <strong>{transaction.transaction_id}</strong>
                    <span>
                      {transaction.line_items} line{" "}
                      {transaction.line_items === 1 ? "item" : "items"}
                    </span>
                  </div>

                  <span className="transaction-date">
                    {formatDateTime(
                      transaction.transaction_date,
                      sales.timezone,
                    )}
                  </span>

                  <strong>{quantity(transaction.units_sold)}</strong>
                  <strong>{currency(transaction.amount)}</strong>
                </div>
              ))}
            </div>
          ) : (
            <div className="overview-empty">
              No transactions are available for this business yet.
            </div>
          )}
        </article>

        <article className="panel insight-panel">
          <div className="panel-heading">
            <div>
              <h2>DAJIS Intelligence</h2>
              <p>Business data and evidence</p>
            </div>
            <div className="intelligence-icon">
              <Brain size={19} />
            </div>
          </div>

          <div className="insight-content">
            <div className="insight-symbol">
              <Lightbulb size={21} />
            </div>

            <div>
              <strong>Connected to imported business records</strong>
              <p>
                Sales metrics use recorded net amounts and distinct
                transaction IDs. Inventory risk uses the latest available
                stock snapshot.
              </p>
            </div>
          </div>

          <div className="insight-footer">
            <span className="status-dot" />
            Imported analytics loaded
          </div>
        </article>
      </section>

      <p className="overview-footnote">
        Sales figures represent recorded imported transactions, not
        independently verified POS completeness. Inventory is based on
        the latest available snapshot, not a live stock feed. Profit and
        growth percentages are not estimated without sufficient supporting
        historical data.
        {inventory.latest_snapshot_date
          ? ` Latest inventory snapshot: ${inventory.latest_snapshot_date}.`
          : ""}
      </p>
    </section>
  );
}
