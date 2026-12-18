import { useEffect, useState } from "react";
import { isAxiosError } from "axios";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Cpu,
  MessageSquare,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import {
  analyzeSentimentBatch,
  getSentimentSummary,
  type SentimentAnalysis as SentimentAnalysisRecord,
  type SentimentLabel,
  type SentimentSummary,
} from "../lib/sentiment";
import "./SentimentAnalysis.css";


const SENTIMENT_ORDER: SentimentLabel[] = [
  "positive",
  "neutral",
  "negative",
  "mixed",
];

const SENTIMENT_COLORS: Record<SentimentLabel, string> = {
  positive: "#55c58a",
  neutral: "#8eace0",
  negative: "#e87979",
  mixed: "#f2a35d",
};


function numberFormat(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 0,
  }).format(value);
}


function percentage(value: number): string {
  return `${Number(value || 0).toFixed(1)}%`;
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


function formatSentiment(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1);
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
      return "Your business role does not allow this action.";
    }

    if (error.response?.status === 404) {
      return "The selected business could not be found.";
    }

    if (error.response?.status === 502) {
      return "The local AI returned an invalid result. No invalid analysis was saved.";
    }

    if (error.response?.status === 503) {
      return "Local AI is unavailable. Please start Ollama and check that Qwen is installed.";
    }

    if (!error.response) {
      return "Could not connect to the DAJIS backend. Check that the API is running.";
    }
  }

  return error instanceof Error
    ? error.message
    : "An unexpected error occurred.";
}


function SentimentBadge({ sentiment }: { sentiment: SentimentLabel }) {
  return (
    <span className={`sentiment-intel-badge ${sentiment}`}>
      <span />
      {formatSentiment(sentiment)}
    </span>
  );
}


function ConfidenceBadge({
  confidence,
}: {
  confidence: "low" | "medium" | "high";
}) {
  return (
    <span className={`sentiment-intel-confidence ${confidence}`}>
      {confidence} confidence
    </span>
  );
}


function AspectPill({
  aspect,
}: {
  aspect: SentimentAnalysisRecord["aspects"][number];
}) {
  return (
    <div className="sentiment-intel-evidence">
      <div className="sentiment-intel-evidence-top">
        <strong>{aspect.aspect}</strong>
        <span className={`sentiment-intel-aspect-label ${aspect.sentiment}`}>
          {aspect.sentiment}
        </span>
      </div>
      <p>“{aspect.evidence}”</p>
    </div>
  );
}


export default function SentimentAnalysis() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;
  const role = activeBusiness?.membership_role;

  const canAnalyze =
    role === "owner" || role === "manager" || role === "analyst";

  const [summary, setSummary] = useState<SentimentSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [batchInfo, setBatchInfo] = useState<{
    analyzed: number;
    cached: number;
    remaining: number;
  } | null>(null);


  useEffect(() => {
    if (!businessId) {
      setSummary(null);
      setLoading(false);
      return;
    }

    const controller = new AbortController();

    async function loadSummary() {
      setLoading(true);
      setError("");

      try {
        const result = await getSentimentSummary(
          businessId!,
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

    void loadSummary();

    return () => controller.abort();
  }, [businessId]);


  async function refreshSummary() {
    if (!businessId) return;

    setRefreshing(true);
    setError("");
    setNotice("");

    try {
      const result = await getSentimentSummary(businessId);
      setSummary(result);
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      setRefreshing(false);
    }
  }


  async function handleAnalyze() {
    if (!businessId || !canAnalyze || analyzing) return;

    setAnalyzing(true);
    setError("");
    setNotice("");
    setBatchInfo(null);

    try {
      const batch = await analyzeSentimentBatch(businessId, 10);

      setBatchInfo({
        analyzed: batch.analyzed_count,
        cached: batch.cached_count,
        remaining: batch.remaining_count,
      });

      const updatedSummary = await getSentimentSummary(businessId);
      setSummary(updatedSummary);

      if (batch.analyzed_count > 0) {
        setNotice(
          `Successfully analyzed ${batch.analyzed_count} review${
            batch.analyzed_count === 1 ? "" : "s"
          }. ${batch.remaining_count} review${
            batch.remaining_count === 1 ? "" : "s"
          } remain.`,
        );
      } else if (batch.cached_count > 0) {
        setNotice(
          "All selected feedback already has a current analysis. No duplicate processing was needed.",
        );
      } else {
        setNotice("There are no customer reviews available to analyze.");
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError));

      // Try to show the latest persisted state even after a failed batch.
      try {
        const updatedSummary = await getSentimentSummary(businessId);
        setSummary(updatedSummary);
      } catch {
        // Preserve the original analysis error.
      }
    } finally {
      setAnalyzing(false);
    }
  }


  const totalReviews = summary?.total_reviews ?? 0;
  const analyzedReviews = summary?.analyzed_reviews ?? 0;
  const pendingReviews = summary?.pending_reviews ?? 0;

  const progress = totalReviews > 0
    ? Math.min(100, (analyzedReviews / totalReviews) * 100)
    : 0;

  const distribution = SENTIMENT_ORDER.map((sentiment) => {
    const existing = summary?.sentiment_distribution.find(
      (item) => item.sentiment === sentiment,
    );

    return {
      sentiment,
      review_count: existing?.review_count ?? 0,
      percentage: existing?.percentage ?? 0,
    };
  });

  const currentModel = summary?.recent_analyses[0]?.model_name;
  const latestAnalysisTime = summary?.recent_analyses[0]?.analyzed_at;


  if (!activeBusiness) {
    return (
      <section className="sentiment-intel-page">
        <div className="sentiment-intel-empty">
          Select a business to view Sentiment Analysis.
        </div>
      </section>
    );
  }


  return (
    <section className="sentiment-intel-page">
      <header className="sentiment-intel-heading">
        <div>
          <div className="sentiment-intel-eyebrow">
            LOCAL AI · CUSTOMER EXPERIENCE UNDERSTANDING
          </div>
          <h1>Sentiment Analysis</h1>
          <p>
            Discover what customers appreciate, what frustrates them,
            and which parts of the shopping experience need attention.
          </p>
        </div>

        <div className="sentiment-intel-header-actions">
          <div className="sentiment-intel-local-badge">
            <Cpu size={14} />
            Local AI engine
          </div>

          <button
            type="button"
            className="sentiment-intel-refresh"
            onClick={() => void refreshSummary()}
            disabled={refreshing || analyzing || loading}
          >
            <RefreshCw
              size={15}
              className={refreshing ? "sentiment-intel-spin" : ""}
            />
            Refresh
          </button>
        </div>
      </header>


      <section className="sentiment-intel-overview">
        <div className="sentiment-intel-overview-top">
          <div>
            <div className="sentiment-intel-section-eyebrow">
              ANALYSIS COVERAGE
            </div>
            <h2>Customer feedback processing</h2>
            <p>
              Analysis is performed on your computer using the configured
              local Ollama model. Reviews are processed in batches of 10.
            </p>
          </div>

          <div className="sentiment-intel-model">
            <Cpu size={16} />
            <div>
              <span>Configured model</span>
              <strong>{currentModel || "Qwen 3.5 4B · Local"}</strong>
            </div>
          </div>
        </div>

        <div className="sentiment-intel-progress-info">
          <strong>
            {numberFormat(analyzedReviews)} of {numberFormat(totalReviews)} reviews analyzed
          </strong>
          <span>{percentage(progress)}</span>
        </div>

        <div
          className="sentiment-intel-progress-track"
          role="progressbar"
          aria-label="Feedback analysis progress"
          aria-valuenow={Math.round(progress)}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className="sentiment-intel-progress-fill"
            style={{ width: `${progress}%` }}
          />
        </div>

        <div className="sentiment-intel-overview-footer">
          <div>
            <span className="sentiment-intel-progress-dot complete" />
            {numberFormat(analyzedReviews)} completed
          </div>
          <div>
            <span className="sentiment-intel-progress-dot pending" />
            {numberFormat(pendingReviews)} pending
          </div>

          {latestAnalysisTime && (
            <div className="sentiment-intel-last-run">
              <Clock3 size={13} />
              Last analysis: {new Date(latestAnalysisTime).toLocaleString("en-IN", {
                dateStyle: "medium",
                timeStyle: "short",
              })}
            </div>
          )}
        </div>

        <div className="sentiment-intel-action-row">
          {canAnalyze ? (
            <button
              type="button"
              className="sentiment-intel-analyze-button"
              onClick={() => void handleAnalyze()}
              disabled={loading || analyzing || pendingReviews === 0}
            >
              {analyzing ? (
                <>
                  <RefreshCw size={17} className="sentiment-intel-spin" />
                  Analyzing feedback...
                </>
              ) : pendingReviews > 0 ? (
                <>
                  <Sparkles size={17} />
                  {analyzedReviews > 0 ? "Analyze next batch" : "Analyze feedback"}
                </>
              ) : totalReviews > 0 ? (
                <>
                  <CheckCircle2 size={17} />
                  All feedback analyzed
                </>
              ) : (
                <>
                  <MessageSquare size={17} />
                  No feedback available
                </>
              )}
            </button>
          ) : (
            <div className="sentiment-intel-viewer-note">
              <ShieldCheck size={16} />
              Your role allows you to view analysis results.
            </div>
          )}

          <span className="sentiment-intel-batch-hint">
            {canAnalyze
              ? "Each run processes up to 10 pending reviews."
              : "Analysis is managed by an owner, manager or analyst."}
          </span>
        </div>
      </section>


      {error && (
        <div className="sentiment-intel-alert" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="sentiment-intel-notice" role="status">
          <CheckCircle2 size={17} />
          <span>{notice}</span>
          {batchInfo && (
            <small>
              This batch: {batchInfo.analyzed} analyzed · {batchInfo.cached} cached · {batchInfo.remaining} remaining
            </small>
          )}
        </div>
      )}


      {loading ? (
        <div className="sentiment-intel-loading">
          <RefreshCw size={20} className="sentiment-intel-spin" />
          Loading sentiment analytics...
        </div>
      ) : summary ? (
        <>
          <section className="sentiment-intel-metrics">
            <article className="sentiment-intel-metric-card">
              <div className="sentiment-intel-metric-top">
                <span>Total customer reviews</span>
                <div className="sentiment-intel-metric-icon reviews">
                  <MessageSquare size={19} />
                </div>
              </div>
              <strong>{numberFormat(totalReviews)}</strong>
              <small>Imported feedback available for analysis</small>
            </article>

            <article className="sentiment-intel-metric-card">
              <div className="sentiment-intel-metric-top">
                <span>Analyzed reviews</span>
                <div className="sentiment-intel-metric-icon analyzed">
                  <CheckCircle2 size={19} />
                </div>
              </div>
              <strong>{numberFormat(analyzedReviews)}</strong>
              <small>Current, validated AI analyses</small>
            </article>

            <article className="sentiment-intel-metric-card">
              <div className="sentiment-intel-metric-top">
                <span>Pending reviews</span>
                <div className="sentiment-intel-metric-icon pending">
                  <Clock3 size={19} />
                </div>
              </div>
              <strong>{numberFormat(pendingReviews)}</strong>
              <small>Waiting for local AI processing</small>
            </article>

            <article className="sentiment-intel-metric-card">
              <div className="sentiment-intel-metric-top">
                <span>Detected aspects</span>
                <div className="sentiment-intel-metric-icon aspects">
                  <Activity size={19} />
                </div>
              </div>
              <strong>{numberFormat(summary.aspect_summary.length)}</strong>
              <small>Distinct topics found in analyzed reviews</small>
            </article>
          </section>


          <section className="sentiment-intel-main-grid">
            <article className="sentiment-intel-panel">
              <div className="sentiment-intel-panel-heading">
                <div>
                  <h2>Sentiment distribution</h2>
                  <p>
                    Classification based on the language in customer reviews
                  </p>
                </div>
                <span className="sentiment-intel-panel-tag">LOCAL AI</span>
              </div>

              {analyzedReviews === 0 ? (
                <div className="sentiment-intel-chart-empty">
                  Run sentiment analysis to see the customer sentiment distribution.
                </div>
              ) : (
                <div className="sentiment-intel-distribution">
                  {distribution.map((item) => (
                    <div className="sentiment-intel-distribution-row" key={item.sentiment}>
                      <div className="sentiment-intel-distribution-label">
                        <span
                          className="sentiment-intel-color-dot"
                          style={{ background: SENTIMENT_COLORS[item.sentiment] }}
                        />
                        <strong>{formatSentiment(item.sentiment)}</strong>
                      </div>

                      <div className="sentiment-intel-distribution-track">
                        <div
                          className="sentiment-intel-distribution-fill"
                          style={{
                            width: `${Math.min(100, item.percentage)}%`,
                            background: SENTIMENT_COLORS[item.sentiment],
                          }}
                        />
                      </div>

                      <strong className="sentiment-intel-distribution-count">
                        {numberFormat(item.review_count)}
                      </strong>
                      <span className="sentiment-intel-distribution-percent">
                        {percentage(item.percentage)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </article>


            <article className="sentiment-intel-panel">
              <div className="sentiment-intel-panel-heading">
                <div>
                  <h2>Customer experience signals</h2>
                  <p>Interpretation of the analyzed review patterns</p>
                </div>
                <Activity size={19} className="sentiment-intel-heading-icon" />
              </div>

              <div className="sentiment-intel-signal-list">
                {[
                  {
                    label: "Positive feedback",
                    count: distribution.find((item) => item.sentiment === "positive")?.review_count ?? 0,
                    icon: TrendingUp,
                    className: "positive",
                    description: "Reviews expressing satisfaction",
                  },
                  {
                    label: "Negative feedback",
                    count: distribution.find((item) => item.sentiment === "negative")?.review_count ?? 0,
                    icon: TrendingDown,
                    className: "negative",
                    description: "Reviews containing dissatisfaction",
                  },
                  {
                    label: "Mixed feedback",
                    count: distribution.find((item) => item.sentiment === "mixed")?.review_count ?? 0,
                    icon: AlertTriangle,
                    className: "mixed",
                    description: "Reviews with positive and negative aspects",
                  },
                ].map((signal) => {
                  const Icon = signal.icon;

                  return (
                    <div className="sentiment-intel-signal" key={signal.label}>
                      <div className={`sentiment-intel-signal-icon ${signal.className}`}>
                        <Icon size={17} />
                      </div>
                      <div>
                        <strong>{signal.label}</strong>
                        <span>{signal.description}</span>
                      </div>
                      <strong className="sentiment-intel-signal-count">
                        {numberFormat(signal.count)}
                      </strong>
                    </div>
                  );
                })}
              </div>
            </article>
          </section>


          <article className="sentiment-intel-panel">
            <div className="sentiment-intel-panel-heading">
              <div>
                <h2>Aspect-level analysis</h2>
                <p>
                  Topics mentioned by customers and their associated sentiment
                </p>
              </div>
              <Sparkles size={19} className="sentiment-intel-heading-icon" />
            </div>

            {summary.aspect_summary.length === 0 ? (
              <div className="sentiment-intel-small-empty">
                No customer aspects have been analyzed yet.
              </div>
            ) : (
              <div className="sentiment-intel-table-wrap">
                <table className="sentiment-intel-table">
                  <thead>
                    <tr>
                      <th>Customer aspect</th>
                      <th>Mentions</th>
                      <th>Positive</th>
                      <th>Neutral</th>
                      <th>Negative</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.aspect_summary.map((aspect) => (
                      <tr key={aspect.aspect}>
                        <td>
                          <strong>{aspect.aspect}</strong>
                        </td>
                        <td>{aspect.mention_count}</td>
                        <td>
                          <span className="sentiment-intel-count positive">
                            {aspect.positive_count}
                          </span>
                        </td>
                        <td>
                          <span className="sentiment-intel-count neutral">
                            {aspect.neutral_count}
                          </span>
                        </td>
                        <td>
                          <span className="sentiment-intel-count negative">
                            {aspect.negative_count}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </article>


          <article className="sentiment-intel-panel sentiment-intel-recent-panel">
            <div className="sentiment-intel-panel-heading">
              <div>
                <h2>Recent analyzed reviews</h2>
                <p>
                  Original customer text with model-detected evidence and explanations
                </p>
              </div>
              <span className="sentiment-intel-panel-tag">VALIDATED RESULTS</span>
            </div>

            {summary.recent_analyses.length === 0 ? (
              <div className="sentiment-intel-small-empty">
                No reviews have been analyzed yet. Start the local AI analysis to see results here.
              </div>
            ) : (
              <div className="sentiment-intel-review-list">
                {summary.recent_analyses.map((review) => (
                  <article
                    className="sentiment-intel-review"
                    key={review.feedback_id}
                  >
                    <div className="sentiment-intel-review-header">
                      <div>
                        <strong>{review.feedback_id}</strong>
                        <span>{formatDateTime(review.submitted_at)}</span>
                      </div>

                      <div className="sentiment-intel-review-labels">
                        <SentimentBadge sentiment={review.overall_sentiment} />
                        <ConfidenceBadge confidence={review.confidence_level} />
                      </div>
                    </div>

                    <blockquote className="sentiment-intel-original-review">
                      “{review.review_text}”
                    </blockquote>

                    {review.aspects.length > 0 && (
                      <div className="sentiment-intel-evidence-grid">
                        {review.aspects.map((aspect, index) => (
                          <AspectPill
                            key={`${review.feedback_id}-${aspect.aspect}-${index}`}
                            aspect={aspect}
                          />
                        ))}
                      </div>
                    )}

                    <div className="sentiment-intel-review-insights">
                      {review.main_complaint && (
                        <div className="sentiment-intel-insight complaint">
                          <div>
                            <TrendingDown size={15} />
                            <strong>Customer complaint</strong>
                          </div>
                          <p>{review.main_complaint}</p>
                        </div>
                      )}

                      {review.main_appreciation && (
                        <div className="sentiment-intel-insight appreciation">
                          <div>
                            <Star size={15} />
                            <strong>Customer appreciation</strong>
                          </div>
                          <p>{review.main_appreciation}</p>
                        </div>
                      )}
                    </div>

                    <div className="sentiment-intel-explanation">
                      <strong>AI explanation</strong>
                      <p>{review.explanation}</p>
                    </div>

                    <div className="sentiment-intel-review-footer">
                      <span>
                        <Cpu size={12} />
                        {review.model_name}
                      </span>
                      <span>
                        {review.explanation_source === "model"
                          ? "Model-generated explanation"
                          : "Evidence-based fallback explanation"}
                      </span>
                      <span>
                        Analyzed {formatDateTime(review.analyzed_at)}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </article>


          <p className="sentiment-intel-footnote">
            Sentiment classifications are generated from review text using
            the configured local AI model. Confidence is a qualitative model
            estimate, not a calibrated probability. Customer star ratings are
            not used to determine sentiment. Original review records remain unchanged.
          </p>
        </>
      ) : (
        <div className="sentiment-intel-empty">
          Sentiment analytics could not be loaded.
        </div>
      )}
    </section>
  );
}
