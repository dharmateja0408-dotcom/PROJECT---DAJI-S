import InventoryObservations from "./InventoryObservations";
import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Clock3,
  Package,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  getInventorySummary,
  type InventorySummary,
  type StockStatus,
} from "../lib/inventory";
import "./InventoryIntelligence.css";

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

function formatDate(value: string | null): string {
  if (!value) return "—";

  const parts = value.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return value;

  return new Date(parts[0], parts[1] - 1, parts[2]).toLocaleDateString(
    "en-IN",
    {
      day: "2-digit",
      month: "short",
      year: "numeric",
    },
  );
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
      return "You do not have permission to view this business's inventory.";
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

function statusLabel(status: StockStatus): string {
  switch (status) {
    case "out_of_stock":
      return "Out of stock";
    case "low_stock":
      return "Low stock";
    case "reorder_level_unset":
      return "Set reorder level";
    case "healthy":
      return "Healthy";
  }
}

export default function InventoryIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [summary, setSummary] = useState<InventorySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!businessId) {
      setSummary(null);
      setLoading(false);
      return;
    }

    const controller = new AbortController();

    async function loadInventory() {
      setLoading(true);
      setError("");

      try {
        const result = await getInventorySummary(
          businessId!,
          50,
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

    void loadInventory();

    return () => controller.abort();
  }, [businessId, refreshKey]);

  if (!activeBusiness) {
    return (
      <section className="inventory-intel-page">
        <div className="inventory-intel-empty">
          Select a business to view Inventory Intelligence.
        </div>
      </section>
    );
  }

  return (
    <section className="inventory-intel-page">
      <header className="inventory-intel-heading">
        <div>
          <div className="inventory-intel-eyebrow">
            STOCK AND INVENTORY ANALYTICS
          </div>
          <h1>Inventory Intelligence</h1>
          <p>
            Monitor stock levels, identify replenishment needs and
            understand inventory value using your imported snapshots.
          </p>
        </div>

        <div className="inventory-intel-heading-actions">
          <div className="inventory-intel-data-badge">
            <span />
            Imported business data
          </div>

          <button
            type="button"
            className="inventory-intel-refresh"
            onClick={() => setRefreshKey((value) => value + 1)}
            disabled={loading}
          >
            <RefreshCw
              size={15}
              className={loading ? "inventory-intel-spin" : ""}
            />
            Refresh
          </button>
        </div>
      </header>

      {error && (
        <div className="inventory-intel-alert" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="inventory-intel-loading">
          <RefreshCw size={20} className="inventory-intel-spin" />
          Loading inventory analytics...
        </div>
      ) : summary?.inventory_safety?.status === "unverified" ? (
        <InventoryObservations reason={summary.inventory_safety.reason} observations={summary.observations} />
      ) : summary ? (
        <>
          <section className="inventory-intel-snapshot-strip">
            <div>
              <Clock3 size={17} />
              <span>Latest inventory snapshot</span>
              <strong>{formatDate(summary.latest_snapshot_date)}</strong>
            </div>
            <div>
              <Package size={17} />
              <span>Products with snapshots</span>
              <strong>
                {summary.product_count.toLocaleString("en-IN")}
              </strong>
            </div>
          </section>

          <section className="inventory-intel-metrics">
            <article className="inventory-intel-metric-card">
              <div className="inventory-intel-metric-top">
                <span>Total stock units</span>
                <div className="inventory-intel-metric-icon units">
                  <Boxes size={19} />
                </div>
              </div>
              <strong>{summary.total_units == null ? "Unavailable" : quantity(summary.total_units)}</strong>
              <small>From latest snapshot per product</small>
            </article>

            <article className="inventory-intel-metric-card">
              <div className="inventory-intel-metric-top">
                <span>Low-stock products</span>
                <div className="inventory-intel-metric-icon low">
                  <TrendingDown size={19} />
                </div>
              </div>
              <strong>{summary.low_stock_count?.toLocaleString("en-IN") ?? "Unavailable"}</strong>
              <small>At or below the reorder level</small>
            </article>

            <article className="inventory-intel-metric-card">
              <div className="inventory-intel-metric-top">
                <span>Out of stock</span>
                <div className="inventory-intel-metric-icon out">
                  <ShieldAlert size={19} />
                </div>
              </div>
              <strong>
                {summary.out_of_stock_count?.toLocaleString("en-IN") ?? "Unavailable"}
              </strong>
              <small>Products with zero available quantity</small>
            </article>

            <article className="inventory-intel-metric-card">
              <div className="inventory-intel-metric-top">
                <span>Known-cost stock value</span>
                <div className="inventory-intel-metric-icon value">
                  <Package size={19} />
                </div>
              </div>
              <strong>{summary.total_inventory_value == null ? "Unavailable" : currency(summary.total_inventory_value)}</strong>
              <small>
                {summary.unvalued_product_count} products without cost data
              </small>
            </article>
          </section>

          {((summary.products_without_snapshot ?? 0) > 0 ||
            (summary.reorder_level_unset_count ?? 0) > 0 ||
            (summary.unvalued_product_count ?? 0) > 0) && (
            <section className="inventory-intel-notices">
              {(summary.products_without_snapshot ?? 0) > 0 && (
                <div className="inventory-intel-notice">
                  <AlertTriangle size={17} />
                  <div>
                    <strong>
                      {summary.products_without_snapshot} products have no
                      inventory snapshot.
                    </strong>
                    <span>
                      These products are in your catalogue but cannot be
                      included in current stock totals.
                    </span>
                  </div>
                </div>
              )}

              {(summary.reorder_level_unset_count ?? 0) > 0 && (
                <div className="inventory-intel-notice">
                  <AlertTriangle size={17} />
                  <div>
                    <strong>
                      {summary.reorder_level_unset_count} products have no
                      reorder level.
                    </strong>
                    <span>
                      Set a reorder level in the product catalogue or provide
                      one in an inventory snapshot to enable low-stock alerts.
                    </span>
                  </div>
                </div>
              )}

              {(summary.unvalued_product_count ?? 0) > 0 && (
                <div className="inventory-intel-notice">
                  <AlertTriangle size={17} />
                  <div>
                    <strong>
                      {summary.unvalued_product_count} products have no
                      available unit cost.
                    </strong>
                    <span>
                      Known-cost stock value excludes products without cost
                      data. Missing costs are not treated as zero.
                    </span>
                  </div>
                </div>
              )}
            </section>
          )}

          <article className="inventory-intel-panel">
            <div className="inventory-intel-panel-heading">
              <div>
                <h2>Product stock overview</h2>
                <p>
                  Latest snapshot for each product, prioritizing stock alerts
                </p>
              </div>
              <span className="inventory-intel-panel-tag">
                REAL INVENTORY DATA
              </span>
            </div>

            {summary.products.length === 0 ? (
              <div className="inventory-intel-empty">
                <Package size={26} />
                <strong>No inventory snapshots found</strong>
                <span>
                  Upload an Inventory dataset through Data Imports to
                  see product stock levels here.
                </span>
              </div>
            ) : (
              <div className="inventory-intel-table-wrap">
                <table className="inventory-intel-table">
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>SKU</th>
                      <th>Snapshot date</th>
                      <th className="numeric">On hand</th>
                      <th className="numeric">Reorder level</th>
                      <th className="numeric">Unit cost</th>
                      <th className="numeric">Stock value</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.products.map((product) => (
                      <tr key={product.sku}>
                        <td>
                          <strong className="inventory-intel-product-name">
                            {product.product_name}
                          </strong>
                          {product.category && (
                            <small className="inventory-intel-category">
                              {product.category}
                            </small>
                          )}
                        </td>
                        <td className="inventory-intel-sku">
                          {product.sku}
                        </td>
                        <td>{formatDate(product.snapshot_date)}</td>
                        <td className="numeric">
                          <strong>
                            {quantity(product.quantity_on_hand)}
                          </strong>
                        </td>
                        <td className="numeric">
                          {product.reorder_level === null
                            ? "Not set"
                            : quantity(product.reorder_level)}
                        </td>
                        <td className="numeric">
                          {product.unit_cost === null
                            ? "Not available"
                            : currency(product.unit_cost)}
                          {product.unit_cost_source && (
                            <small className="inventory-intel-cost-source">
                              {product.unit_cost_source === "snapshot"
                                ? "Snapshot cost"
                                : "Catalogue cost"}
                            </small>
                          )}
                        </td>
                        <td className="numeric">
                          <strong>
                            {product.inventory_value === null
                              ? "Not valued"
                              : currency(product.inventory_value)}
                          </strong>
                        </td>
                        <td>
                          <span
                            className={`inventory-intel-status status-${product.stock_status}`}
                          >
                            {product.stock_status === "healthy" ? (
                              <CheckCircle2 size={12} />
                            ) : (
                              <AlertTriangle size={12} />
                            )}
                            {statusLabel(product.stock_status)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {summary.products_truncated && (
              <p className="inventory-intel-muted-note">
                Showing the first {summary.products.length} products.
                The API reports {summary.product_count} products with
                inventory snapshots.
              </p>
            )}
          </article>

          <p className="inventory-intel-footnote">
            Inventory represents the latest available snapshot for each
            product, not a live stock feed. Stock value uses the snapshot
            unit cost when available, otherwise the product catalogue cost.
            Products without cost data are excluded from the known-cost value.
          </p>
        </>
      ) : (
        <div className="inventory-intel-empty">
          Inventory analytics could not be loaded.
        </div>
      )}
    </section>
  );
}
