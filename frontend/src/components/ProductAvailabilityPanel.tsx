import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import {
  Activity,
  AlertCircle,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Package,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  getProductAvailabilitySummary,
  type ProductAvailabilitySummary,
} from "../lib/productAvailability";
import "./ProductAvailabilityPanel.css";

interface ProductAvailabilityPanelProps {
  businessId: string;
  businessTimezone: string;
  lookbackDays: number;
  refreshVersion: number;
}

function numeric(value: number | string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function formatNumber(value: number | string): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(numeric(value));
}

function formatPercent(value: number | string | null): string {
  if (value === null) {
    return "N/A";
  }

  return `${formatNumber(value)}%`;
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

function businessToday(timezone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  );

  if (!values.year || !values.month || !values.day) {
    throw new Error("Could not determine the business-local date.");
  }

  return `${values.year}-${values.month}-${values.day}`;
}

function displayDate(value: string): string {
  const [year, month, day] = value.split("-").map(Number);

  return new Date(year, month - 1, day).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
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

    if (error.response?.status === 404) {
      return "The selected business could not be found.";
    }

    if (!error.response) {
      return "Could not connect to the DAJIS backend. Check that the API is running.";
    }
  }

  return error instanceof Error
    ? error.message
    : "Could not load product availability analytics.";
}

interface AvailabilityMetricProps {
  label: string;
  value: string;
  description: string;
  icon: React.ReactNode;
  tone: "orange" | "blue" | "green" | "red";
}

function AvailabilityMetric({
  label,
  value,
  description,
  icon,
  tone,
}: AvailabilityMetricProps) {
  return (
    <article className="availability-metric">
      <div className="availability-metric-top">
        <span>{label}</span>
        <div className={`availability-metric-icon ${tone}`}>{icon}</div>
      </div>
      <strong>{value}</strong>
      <small>{description}</small>
    </article>
  );
}

export default function ProductAvailabilityPanel({
  businessId,
  businessTimezone,
  lookbackDays,
  refreshVersion,
}: ProductAvailabilityPanelProps) {
  const [summary, setSummary] =
    useState<ProductAvailabilitySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadAvailability() {
      setLoading(true);
      setError("");
      setSummary(null);

      try {
        // Exclude today so the window contains only completed calendar dates.
        const endDate = shiftDate(businessToday(businessTimezone), -1);
        const startDate = shiftDate(endDate, -(lookbackDays - 1));

        const result = await getProductAvailabilitySummary(
          businessId,
          {
            start_date: startDate,
            end_date: endDate,
            product_limit: 50,
          },
          controller.signal,
        );

        if (!controller.signal.aborted) {
          setSummary(result);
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

    void loadAvailability();

    return () => controller.abort();
  }, [businessId, businessTimezone, lookbackDays, refreshVersion]);

  return (
    <section className="predictive-panel availability-panel">
      <div className="predictive-panel-heading availability-heading">
        <div>
          <h2>Product Availability Intelligence</h2>
          <p>
            Recorded product availability and stockout evidence.
            Missing records remain unknown, not assumed in stock.
          </p>
        </div>
        <Activity size={20} />
      </div>

      {loading ? (
        <div className="availability-state">
          <span className="availability-spinner" />
          <strong>Analysing product availability evidence</strong>
          <small>
            Checking daily records using the business timezone.
          </small>
        </div>
      ) : error ? (
        <div className="availability-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      ) : summary ? (
        <>
          <div className="availability-period">
            <CalendarDays size={14} />
            <span>
              {displayDate(summary.requested_start_date)} –{" "}
              {displayDate(summary.requested_end_date)}
            </span>
            <span className="availability-period-meta">
              {summary.calendar_days} calendar days · {businessTimezone}
            </span>
          </div>

          <div className="availability-metrics">
            <AvailabilityMetric
              label="Evidence coverage"
              value={formatPercent(summary.evidence_coverage_percent)}
              description={`${formatNumber(summary.evidence_product_days)} of ${formatNumber(summary.product_day_slots)} product-calendar dates recorded`}
              icon={<Package size={17} />}
              tone="orange"
            />
            <AvailabilityMetric
              label="Complete observations"
              value={formatPercent(summary.complete_observation_coverage_percent)}
              description={`${formatNumber(summary.complete_observation_product_days)} product-calendar dates fully observed`}
              icon={<ShieldCheck size={17} />}
              tone="green"
            />
            <AvailabilityMetric
              label="Observed availability"
              value={formatPercent(summary.observed_availability_percent)}
              description={`${formatNumber(summary.available_minutes)} available of ${formatNumber(summary.observed_minutes)} observed minutes`}
              icon={<Clock3 size={17} />}
              tone="blue"
            />
            <AvailabilityMetric
              label="Confirmed full stockouts"
              value={formatNumber(summary.full_stockout_product_days)}
              description="Complete observation days with zero available minutes"
              icon={<ShieldAlert size={17} />}
              tone="red"
            />
          </div>

          <div className="availability-evidence-strip">
            <div>
              <span className="availability-strip-dot partial" />
              <span>Partial observations</span>
              <strong>
                {formatNumber(summary.partial_observation_product_days)}
              </strong>
            </div>
            <div>
              <span className="availability-strip-dot unknown" />
              <span>Unknown product dates</span>
              <strong>{formatNumber(summary.unknown_product_days)}</strong>
            </div>
            <div>
              <span className="availability-strip-dot stockout" />
              <span>Complete partial-stockout days</span>
              <strong>
                {formatNumber(summary.partial_stockout_product_days)}
              </strong>
            </div>
            <div>
              <span className="availability-strip-dot complete" />
              <span>Complete days with no stockout</span>
              <strong>
                {formatNumber(summary.complete_no_stockout_product_days)}
              </strong>
            </div>
          </div>

          <div className="availability-table-heading">
            <div>
              <h3>Product-level evidence</h3>
              <p>
                {formatNumber(summary.catalogue_product_count)} catalogue
                products · {formatNumber(summary.products_returned)} displayed
              </p>
            </div>
            {summary.products_truncated > 0 && (
              <span className="availability-truncated">
                {formatNumber(summary.products_truncated)} more not displayed
              </span>
            )}
          </div>

          {summary.products.length === 0 ? (
            <div className="predictive-table-empty">
              No catalogue products exist for this business yet.
            </div>
          ) : (
            <div className="predictive-table-wrap availability-table-wrap">
              <table className="predictive-table availability-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>SKU</th>
                    <th className="numeric">Evidence</th>
                    <th className="numeric">Complete</th>
                    <th className="numeric">Partial</th>
                    <th className="numeric">Unknown</th>
                    <th className="numeric">Full stockout</th>
                    <th className="numeric">Partial stockout</th>
                    <th className="numeric">Observed availability</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.products.map((product) => (
                    <tr key={product.sku}>
                      <td>
                        <div className="availability-product-name">
                          <strong>{product.product_name}</strong>
                          <small>{product.category ?? "Uncategorised"}</small>
                        </div>
                      </td>
                      <td>{product.sku}</td>
                      <td className="numeric">
                        {formatNumber(product.evidence_days)}
                      </td>
                      <td className="numeric">
                        {formatNumber(product.complete_observation_days)}
                      </td>
                      <td className="numeric">
                        {formatNumber(product.partial_observation_days)}
                      </td>
                      <td className="numeric availability-unknown-cell">
                        {formatNumber(product.unknown_calendar_days)}
                      </td>
                      <td className="numeric availability-stockout-cell">
                        {formatNumber(product.full_stockout_days)}
                      </td>
                      <td className="numeric">
                        {formatNumber(product.partial_stockout_days)}
                      </td>
                      <td className="numeric availability-percent-cell">
                        {formatPercent(product.observed_availability_percent)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {summary.evidence_product_days === 0 && (
            <div className="availability-no-evidence">
              <AlertCircle size={16} />
              No daily availability evidence has been recorded in this
              period. All product dates remain unknown.
            </div>
          )}

          <div className="availability-disclaimer">
            <CheckCircle2 size={15} />
            <p>
              Confirmed stockouts are counted only when an observation is
              marked complete. Partial observations contribute to monitored
              minute metrics but cannot establish a full-day stockout.
              Calendar dates without records are unknown; they are not
              assumed to be trading days.
            </p>
          </div>
        </>
      ) : (
        <div className="availability-state">
          No availability summary is available.
        </div>
      )}
    </section>
  );
}
