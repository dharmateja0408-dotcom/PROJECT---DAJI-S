import { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Database,
  Filter,
  Globe,
  History,
  Lightbulb,
  Package,
  RotateCcw,
  RefreshCw,
  ShieldAlert,
  ShoppingCart,
  Sparkles,
  Users,
  XCircle,
} from "lucide-react";

import { useAuth } from "../auth/AuthContext";
import {
  getDecisionHistory,
  getDecisionRecommendations,
  updateDecisionStatus,
  type DecisionLifecycleStatus,
  type DecisionPriority,
  type DecisionRecommendation,
  type DecisionRecommendationsResponse,
  type DecisionStatus,
  type DecisionStatusHistoryResponse,
} from "../lib/decisions";

import "./DecisionHub.css";

type PriorityFilter = "all" | DecisionPriority;

function formatDate(value: string): string {
  const parts = value.split("-");
  if (parts.length !== 3) return value;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;

  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

const categoryIcons = {
  inventory: Package,
  availability: Package,
  sales: ShoppingCart,
  customer_feedback: Users,
  market: Globe,
};

function priorityLabel(priority: DecisionPriority): string {
  return priority.charAt(0).toUpperCase() + priority.slice(1);
}

function errorMessage(error: unknown): string {
  const detail = (
    error as {
      response?: { data?: { detail?: unknown } };
    }
  )?.response?.data?.detail;

  if (typeof detail === "string") return detail;

  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "object" && item !== null && "msg" in item) {
          return String(item.msg);
        }
        return String(item);
      })
      .join(", ");
  }

  return error instanceof Error
    ? error.message
    : "Could not load business recommendations.";
}

function lifecycleLabel(status: DecisionLifecycleStatus): string {
  const labels: Record<DecisionLifecycleStatus, string> = {
    pending: "Pending",
    accepted: "Accepted",
    dismissed: "Dismissed",
    completed: "Completed",
  };
  return labels[status];
}

function RecommendationCard({
  recommendation,
  businessId,
  canManage,
  lookbackDays,
  horizonDays,
  onStatusChanged,
}: {
  recommendation: DecisionRecommendation;
  businessId: string;
  canManage: boolean;
  lookbackDays: number;
  horizonDays: number;
  onStatusChanged: () => void;
}) {
  const Icon = categoryIcons[recommendation.category];
  const [updating, setUpdating] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [history, setHistory] =
    useState<DecisionStatusHistoryResponse | null>(null);
  const [historyEmpty, setHistoryEmpty] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const loadHistory = async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    setHistoryEmpty(false);

    try {
      const result = await getDecisionHistory(
        businessId,
        recommendation.recommendation_id,
        lookbackDays,
        horizonDays,
      );
      setHistory(result);
    } catch (requestError) {
      const responseStatus = (
        requestError as { response?: { status?: number } }
      )?.response?.status;

      if (responseStatus === 404) {
        setHistory(null);
        setHistoryEmpty(true);
      } else {
        setHistoryError(errorMessage(requestError));
      }
    } finally {
      setHistoryLoading(false);
    }
  };

  const toggleHistory = () => {
    if (historyOpen) {
      setHistoryOpen(false);
      return;
    }

    setHistoryOpen(true);
    if (history === null && !historyEmpty && !historyLoading) {
      void loadHistory();
    }
  };

  const changeStatus = async (nextStatus: DecisionStatus) => {
    setUpdating(true);
    setActionError(null);

    try {
      await updateDecisionStatus(
        businessId,
        recommendation.recommendation_id,
        nextStatus,
        lookbackDays,
        horizonDays,
      );
      setHistory(null);
      setHistoryEmpty(false);
      onStatusChanged();
      if (historyOpen) void loadHistory();
    } catch (requestError) {
      setActionError(errorMessage(requestError));
    } finally {
      setUpdating(false);
    }
  };

  const lifecycleStatus = recommendation.lifecycle_status;

  return (
    <article
      className={`decision-card decision-card-${recommendation.priority}`}
    >
      <div className="decision-card-header">
        <div className="decision-card-title-group">
          <div className="decision-card-icon">
            <Icon size={19} />
          </div>

          <div>
            <span className="decision-rule-id">{recommendation.rule_id}</span>
            <h3>{recommendation.title}</h3>
          </div>
        </div>

        <span className={`decision-priority priority-${recommendation.priority}`}>
          {recommendation.priority === "high" && <AlertTriangle size={13} />}
          {priorityLabel(recommendation.priority)}
        </span>
      </div>

      <div className="decision-lifecycle-row">
        <span
          className={`decision-lifecycle-badge decision-lifecycle-${lifecycleStatus}`}
        >
          {lifecycleLabel(lifecycleStatus)}
        </span>
        {recommendation.lifecycle_updated_at && (
          <span className="decision-lifecycle-updated">
            Updated {formatDateTime(recommendation.lifecycle_updated_at)}
          </span>
        )}
      </div>

      <p className="decision-summary">{recommendation.summary}</p>

      <section className="decision-action">
        <div className="decision-section-label">
          <Lightbulb size={14} />
          Recommended action
        </div>
        <p>{recommendation.recommended_action}</p>
      </section>

      {recommendation.affected_products.length > 0 && (
        <section className="decision-products">
          <div className="decision-section-label">
            <Package size={14} />
            Affected products
          </div>

          <div className="decision-product-list">
            {recommendation.affected_products.map((product) => (
              <div className="decision-product-row" key={product.sku}>
                <div>
                  <strong>{product.product_name}</strong>
                  <span>SKU: {product.sku}</span>
                </div>

                <div className="decision-product-values">
                  {product.quantity_on_hand !== null && (
                    <span>Stock: {product.quantity_on_hand}</span>
                  )}
                  {product.reorder_level !== null && (
                    <span>Reorder level: {product.reorder_level}</span>
                  )}
                  {product.full_stockout_days !== null && (
                    <span>
                      Full stockout days: {product.full_stockout_days}
                    </span>
                  )}
                  {product.snapshot_date && (
                    <span>Snapshot: {formatDate(product.snapshot_date)}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="decision-evidence">
        <div className="decision-section-label">
          <Database size={14} />
          Evidence
        </div>

        <div className="decision-evidence-list">
          {recommendation.evidence.map((item, index) => (
            <div
              className="decision-evidence-item"
              key={`${item.source}-${item.metric}-${index}`}
            >
              <div className="decision-evidence-heading">
                <strong>{item.metric.replaceAll("_", " ")}</strong>
                <span>{item.source.replaceAll("_", " ")}</span>
              </div>

              <p>{item.observed_value}</p>

              <div className="decision-evidence-meta">
                <span>{item.scope.replaceAll("_", " ")}</span>
                {item.observed_on && (
                  <span>{formatDate(item.observed_on)}</span>
                )}
              </div>

              {item.note && <small>{item.note}</small>}
            </div>
          ))}
        </div>
      </section>

      {recommendation.limitations.length > 0 && (
        <section className="decision-limitations">
          <div className="decision-section-label">
            <ShieldAlert size={14} />
            Limitations and cautions
          </div>

          <ul>
            {recommendation.limitations.map((limitation, index) => (
              <li key={`${index}-${limitation}`}>{limitation}</li>
            ))}
          </ul>
        </section>
      )}

      <section className="decision-lifecycle-controls">
        <div className="decision-lifecycle-actions">
          {canManage && lifecycleStatus === "pending" && (
            <>
              <button
                className="decision-status-button decision-status-accept"
                type="button"
                disabled={updating}
                onClick={() => void changeStatus("accepted")}
              >
                <CheckCircle2 size={14} />
                Accept
              </button>
              <button
                className="decision-status-button decision-status-dismiss"
                type="button"
                disabled={updating}
                onClick={() => void changeStatus("dismissed")}
              >
                <XCircle size={14} />
                Dismiss
              </button>
            </>
          )}

          {canManage && lifecycleStatus === "accepted" && (
            <>
              <button
                className="decision-status-button decision-status-complete"
                type="button"
                disabled={updating}
                onClick={() => void changeStatus("completed")}
              >
                <CheckCircle2 size={14} />
                Mark completed
              </button>
              <button
                className="decision-status-button decision-status-dismiss"
                type="button"
                disabled={updating}
                onClick={() => void changeStatus("dismissed")}
              >
                <XCircle size={14} />
                Dismiss
              </button>
            </>
          )}

          {canManage && lifecycleStatus === "dismissed" && (
            <button
              className="decision-status-button decision-status-reopen"
              type="button"
              disabled={updating}
              onClick={() => void changeStatus("accepted")}
            >
              <RotateCcw size={14} />
              Reopen
            </button>
          )}

          {updating && <span className="decision-status-saving">Saving…</span>}
          {!canManage && (
            <span className="decision-status-readonly">Read-only access</span>
          )}
        </div>

        <button
          className="decision-history-toggle"
          type="button"
          onClick={toggleHistory}
          aria-expanded={historyOpen}
        >
          <History size={14} />
          {historyOpen ? "Hide history" : "View history"}
        </button>
      </section>

      {actionError && (
        <p className="decision-lifecycle-error" role="alert">
          {actionError}
        </p>
      )}

      {historyOpen && (
        <section className="decision-history-panel">
          <div className="decision-section-label">
            <History size={14} />
            Recommendation status history
          </div>

          {historyLoading ? (
            <p className="decision-history-message">Loading audit history…</p>
          ) : historyError ? (
            <p className="decision-lifecycle-error" role="alert">
              {historyError}
            </p>
          ) : historyEmpty ? (
            <p className="decision-history-message">
              No status changes have been recorded yet.
            </p>
          ) : history && history.events.length > 0 ? (
            <ol className="decision-history-list">
              {history.events.map((event) => (
                <li key={event.id} className="decision-history-event">
                  <div className="decision-history-event-heading">
                    <strong>
                      {lifecycleLabel(event.from_status ?? "pending")} → {lifecycleLabel(event.to_status)}
                    </strong>
                    <time dateTime={event.created_at}>
                      {formatDateTime(event.created_at)}
                    </time>
                  </div>
                  <span className="decision-history-actor">
                    {event.actor_user_id
                      ? `Actor ${event.actor_user_id.slice(0, 8)}`
                      : "System"}
                  </span>
                  {event.note && <p>{event.note}</p>}
                </li>
              ))}
            </ol>
          ) : (
            <p className="decision-history-message">
              No lifecycle events are available.
            </p>
          )}
        </section>
      )}
    </article>
  );
}

export default function DecisionHub() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const canManageDecisions =
    activeBusiness?.membership_role === "owner" ||
    activeBusiness?.membership_role === "manager" ||
    activeBusiness?.membership_role === "analyst";

  const [lookbackDays, setLookbackDays] = useState(90);
  const [horizonDays, setHorizonDays] = useState(7);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [priorityFilter, setPriorityFilter] =
    useState<PriorityFilter>("all");

  const [data, setData] =
    useState<DecisionRecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadRecommendations() {
      if (!businessId) {
        setData(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      setError(null);

      try {
        const result = await getDecisionRecommendations(
          businessId,
          lookbackDays,
          horizonDays,
        );

        if (!cancelled) setData(result);
      } catch (requestError) {
        if (!cancelled) {
          setData(null);
          setError(errorMessage(requestError));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadRecommendations();

    return () => {
      cancelled = true;
    };
  }, [businessId, lookbackDays, horizonDays, refreshVersion]);

  const recommendations = data?.recommendations ?? [];

  const filteredRecommendations =
    priorityFilter === "all"
      ? recommendations
      : recommendations.filter(
          (item) => item.priority === priorityFilter,
        );

  const counts = {
    high: recommendations.filter((item) => item.priority === "high").length,
    medium: recommendations.filter((item) => item.priority === "medium").length,
    low: recommendations.filter((item) => item.priority === "low").length,
  };

  if (!activeBusiness) {
    return (
      <section className="decision-empty">
        <Lightbulb size={28} />
        <h2>Select a business</h2>
        <p>Select a business to view its decision recommendations.</p>
      </section>
    );
  }

  return (
    <section className="decision-hub">
      <header className="decision-heading">
        <div>
          <span className="decision-eyebrow">
            <Sparkles size={14} />
            EVIDENCE-BASED BUSINESS DECISIONS
          </span>

          <h1>Decision Hub</h1>

          <p>
            Recommended actions based on verified DAJIS business analytics
            for <strong>{activeBusiness.name}</strong>.
          </p>
        </div>

        <button
          className="decision-refresh"
          type="button"
          onClick={() => setRefreshVersion((value) => value + 1)}
          disabled={loading}
        >
          <RefreshCw
            size={15}
            className={loading ? "decision-spin" : ""}
          />
          Refresh
        </button>
      </header>

      <section className="decision-controls panel">
        <div className="decision-control-intro">
          <Clock3 size={17} />
          <div>
            <strong>Decision context</strong>
            <span>Business timezone: {activeBusiness.timezone}</span>
          </div>
        </div>

        <div className="decision-control-fields">
          <label>
            <span>Historical window</span>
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
              <option value={7}>7 days</option>
              <option value={14}>14 days</option>
              <option value={28}>28 days</option>
            </select>
          </label>
        </div>
      </section>

      {error && (
        <div className="decision-alert decision-alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setRefreshVersion((value) => value + 1)}
          >
            Try again
          </button>
        </div>
      )}

      {loading ? (
        <section className="decision-loading panel">
          <RefreshCw size={24} className="decision-spin" />
          <strong>Evaluating business evidence...</strong>
          <span>
            Reviewing inventory, sales, availability and customer signals.
          </span>
        </section>
      ) : data ? (
        <>
          <section className="decision-summary-grid">
            <article className="decision-stat-card">
              <span>Recommendations</span>
              <strong>{data.recommendation_count}</strong>
              <small>Current evidence and tracked decisions</small>
            </article>

            <article className="decision-stat-card">
              <span>High priority</span>
              <strong className="decision-stat-high">{counts.high}</strong>
              <small>Requires attention first</small>
            </article>

            <article className="decision-stat-card">
              <span>Medium priority</span>
              <strong className="decision-stat-medium">{counts.medium}</strong>
              <small>Review operational action</small>
            </article>

            <article className="decision-stat-card">
              <span>Low priority</span>
              <strong className="decision-stat-low">{counts.low}</strong>
              <small>Human review signals</small>
            </article>
          </section>

          <section className="decision-validation panel">
            <div className="decision-validation-icon">
              {data.validation.status === "passed" ? (
                <CheckCircle2 size={20} />
              ) : data.validation.status === "passed_with_suppressions" ? (
                <ShieldAlert size={20} />
              ) : (
                <Lightbulb size={20} />
              )}
            </div>

            <div className="decision-validation-content">
              <strong>
                Evidence validation:{" "}
                {data.validation.status.replaceAll("_", " ")}
              </strong>

              <p>
                {data.validation.validated_count} validated from{" "}
                {data.validation.input_count} generated recommendations.
                {" "}
                {data.validation.suppressed_count} suppressed and{" "}
                {data.validation.duplicate_count} duplicates removed.
              </p>

              {data.validation.warnings.length > 0 && (
                <ul>
                  {data.validation.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="decision-results-heading">
            <div>
              <span className="decision-eyebrow">ACTIONABLE INSIGHTS</span>
              <h2>Business recommendations</h2>
              <p>
                Period: {formatDate(data.decision_period_start)} –{" "}
                {formatDate(data.decision_period_end)}
              </p>
            </div>

            <label className="decision-filter">
              <Filter size={15} />
              <select
                value={priorityFilter}
                onChange={(event) =>
                  setPriorityFilter(event.target.value as PriorityFilter)
                }
                aria-label="Filter recommendations by priority"
              >
                <option value="all">All priorities</option>
                <option value="high">High priority</option>
                <option value="medium">Medium priority</option>
                <option value="low">Low priority</option>
              </select>
            </label>
          </section>

          {filteredRecommendations.length > 0 ? (
            <section className="decision-card-list">
              {filteredRecommendations.map((recommendation) => (
                <RecommendationCard
                  key={recommendation.recommendation_id}
                  recommendation={recommendation}
                  businessId={activeBusiness.id}
                  canManage={canManageDecisions}
                  lookbackDays={lookbackDays}
                  horizonDays={horizonDays}
                  onStatusChanged={() =>
                    setRefreshVersion((value) => value + 1)
                  }
                />
              ))}
            </section>
          ) : (
            <section className="decision-empty panel">
              <CheckCircle2 size={30} />
              <h2>
                {recommendations.length === 0
                  ? "No validated recommendations"
                  : "No recommendations in this priority"}
              </h2>
              <p>
                {recommendations.length === 0
                  ? "The current rules did not identify any actionable issues in the available evidence. This does not guarantee that the business has no operational problems."
                  : "Try selecting another priority to see the remaining recommendations."}
              </p>
            </section>
          )}

          <footer className="decision-data-footer">
            <span>
              <Database size={13} />
              Deterministic rules · Version {data.rule_engine_version}
            </span>
            <span>
              Generated {formatDateTime(data.generated_at)}
            </span>
          </footer>
        </>
      ) : !error ? (
        <section className="decision-empty panel">
          <AlertCircle size={28} />
          <h2>Decision data unavailable</h2>
          <p>DAJIS did not return a recommendations response.</p>
        </section>
      ) : null}
    </section>
  );
}
