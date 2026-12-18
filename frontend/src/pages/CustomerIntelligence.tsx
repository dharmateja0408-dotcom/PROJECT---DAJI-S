import { useEffect, useMemo, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import {
  AlertCircle,
  CalendarDays,
  MessageSquare,
  RefreshCw,
  Star,
  Store,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../auth/AuthContext";
import {
  getCustomerIntelligenceSummary,
  type CustomerIntelligenceSummary,
} from "../lib/customerIntelligence";
import "./CustomerIntelligence.css";


function formatDay(value: string): string {
  const [year, month, day] = value.split("-").map(Number);

  if (!year || !month || !day) return value;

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


function numberFormat(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 0,
  }).format(value);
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
      return "You do not have permission to view this business's customer feedback.";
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


function RatingStars({
  rating,
  size = 15,
}: {
  rating: number;
  size?: number;
}) {
  return (
    <span
      className="customer-intel-stars"
      aria-label={`${rating} out of 5 stars`}
    >
      {Array.from({ length: 5 }, (_, index) => (
        <Star
          key={index}
          size={size}
          fill={index < rating ? "#f5a044" : "none"}
          color={index < rating ? "#f5a044" : "#596273"}
          strokeWidth={1.8}
        />
      ))}
    </span>
  );
}


export default function CustomerIntelligence() {
  const { activeBusiness } = useAuth();
  const businessId = activeBusiness?.id;

  const [summary, setSummary] =
    useState<CustomerIntelligenceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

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

    async function loadCustomerIntelligence() {
      setLoading(true);
      setError("");

      try {
        const result = await getCustomerIntelligenceSummary(
          businessId!,
          {
            start_date: appliedStartDate || undefined,
            end_date: appliedEndDate || undefined,
            recent_limit: 10,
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

    void loadCustomerIntelligence();

    return () => controller.abort();
  }, [businessId, appliedStartDate, appliedEndDate, refreshKey]);


  const trendData = useMemo(
    () =>
      (summary?.daily_feedback ?? []).map((item) => ({
        day: formatDay(item.feedback_date),
        average_rating: Number(item.average_rating),
        review_count: item.review_count,
      })),
    [summary],
  );

  const channelData = useMemo(
    () =>
      (summary?.channel_breakdown ?? []).map((item) => ({
        channel: item.channel,
        review_count: item.review_count,
        average_rating: Number(item.average_rating),
      })),
    [summary],
  );

  const fiveStarCount = useMemo(
    () =>
      summary?.rating_distribution.find((item) => item.rating === 5)
        ?.review_count ?? 0,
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
      <section className="customer-intel-page">
        <div className="customer-intel-empty">
          Select a business to view Customer Intelligence.
        </div>
      </section>
    );
  }


  return (
    <section className="customer-intel-page">
      <header className="customer-intel-heading">
        <div>
          <div className="customer-intel-eyebrow">
            CUSTOMER EXPERIENCE ANALYTICS
          </div>
          <h1>Customer Intelligence</h1>
          <p>
            Understand customer feedback, monitor ratings and explore
            review patterns using your imported customer records.
          </p>
        </div>

        <div className="customer-intel-heading-actions">
          <div className="customer-intel-data-badge">
            <span />
            Imported business data
          </div>

          <button
            type="button"
            className="customer-intel-refresh"
            onClick={() => setRefreshKey((value) => value + 1)}
            disabled={loading}
          >
            <RefreshCw
              size={15}
              className={loading ? "customer-intel-spin" : ""}
            />
            Refresh
          </button>
        </div>
      </header>


      <section className="customer-intel-filter-panel">
        <div className="customer-intel-filter-title">
          <CalendarDays size={17} />
          <strong>Reporting period</strong>
          <span>
            Business timezone: {summary?.timezone ?? activeBusiness.timezone}
          </span>
        </div>

        <form
          className="customer-intel-filter-form"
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
            className="customer-intel-apply-button"
            disabled={loading}
          >
            Apply filters
          </button>

          <button
            type="button"
            className="customer-intel-clear-button"
            onClick={clearFilters}
            disabled={
              loading ||
              (!startDate &&
                !endDate &&
                !appliedStartDate &&
                !appliedEndDate)
            }
          >
            Clear
          </button>
        </form>

        {filterError && (
          <p className="customer-intel-filter-error" role="alert">
            {filterError}
          </p>
        )}
      </section>


      {error && (
        <div className="customer-intel-alert" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}


      {loading ? (
        <div className="customer-intel-loading">
          <RefreshCw size={20} className="customer-intel-spin" />
          Loading customer analytics...
        </div>
      ) : summary ? (
        <>
          <section className="customer-intel-metrics">
            <article className="customer-intel-metric-card">
              <div className="customer-intel-metric-top">
                <span>Total reviews</span>
                <div className="customer-intel-metric-icon reviews">
                  <MessageSquare size={19} />
                </div>
              </div>
              <strong>{numberFormat(summary.total_reviews)}</strong>
              <small>Imported customer feedback records</small>
            </article>

            <article className="customer-intel-metric-card">
              <div className="customer-intel-metric-top">
                <span>Average rating</span>
                <div className="customer-intel-metric-icon rating">
                  <Star size={19} />
                </div>
              </div>
              <strong>
                {summary.average_rating === null
                  ? "—"
                  : `${Number(summary.average_rating).toFixed(2)} / 5`}
              </strong>
              <small>Average of recorded customer star ratings</small>
            </article>

            <article className="customer-intel-metric-card">
              <div className="customer-intel-metric-top">
                <span>5-star reviews</span>
                <div className="customer-intel-metric-icon positive">
                  <Star size={19} />
                </div>
              </div>
              <strong>{numberFormat(fiveStarCount)}</strong>
              <small>Reviews with the highest rating</small>
            </article>

            <article className="customer-intel-metric-card">
              <div className="customer-intel-metric-top">
                <span>Feedback channels</span>
                <div className="customer-intel-metric-icon channels">
                  <Store size={19} />
                </div>
              </div>
              <strong>
                {numberFormat(summary.channel_breakdown.length)}
              </strong>
              <small>Distinct recorded feedback channels</small>
            </article>
          </section>


          <section className="customer-intel-main-grid">
            <article className="customer-intel-panel">
              <div className="customer-intel-panel-heading">
                <div>
                  <h2>Customer rating trend</h2>
                  <p>
                    Daily average star rating, grouped by business-local date
                  </p>
                </div>
                <span className="customer-intel-panel-tag">REAL DATA</span>
              </div>

              {trendData.length === 0 ? (
                <div className="customer-intel-chart-empty">
                  No feedback trend is available for this reporting period.
                </div>
              ) : (
                <div className="customer-intel-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trendData}>
                      <defs>
                        <linearGradient
                          id="customerRatingFill"
                          x1="0"
                          y1="0"
                          x2="0"
                          y2="1"
                        >
                          <stop
                            offset="0%"
                            stopColor="#f5a044"
                            stopOpacity={0.28}
                          />
                          <stop
                            offset="100%"
                            stopColor="#f5a044"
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
                        domain={[0, 5]}
                        ticks={[0, 1, 2, 3, 4, 5]}
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#858d9c", fontSize: 11 }}
                        width={35}
                      />

                      <Tooltip
                        contentStyle={{
                          background: "#171c27",
                          border: "1px solid #303747",
                          borderRadius: "10px",
                        }}
                        labelStyle={{ color: "#aeb7c6" }}
                        formatter={(value, name) => {
                          if (name === "Average rating") {
                            return [
                              `${Number(value ?? 0).toFixed(2)} / 5`,
                              "Average rating",
                            ];
                          }

                          return [
                            numberFormat(Number(value ?? 0)),
                            "Reviews",
                          ];
                        }}
                      />

                      <Area
                        type="monotone"
                        dataKey="average_rating"
                        name="Average rating"
                        stroke="#f5a044"
                        strokeWidth={2.5}
                        fill="url(#customerRatingFill)"
                        activeDot={{
                          r: 5,
                          fill: "#f5a044",
                          stroke: "#171c27",
                        }}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>


            <article className="customer-intel-panel">
              <div className="customer-intel-panel-heading">
                <div>
                  <h2>Rating distribution</h2>
                  <p>How customers rated their experience</p>
                </div>
                <Star size={19} className="customer-intel-heading-icon" />
              </div>

              <div className="customer-intel-rating-list">
                {summary.rating_distribution.map((item) => {
                  const percentage = Math.min(
                    100,
                    Math.max(0, Number(item.percentage) || 0),
                  );

                  return (
                    <div className="customer-intel-rating-row" key={item.rating}>
                      <div className="customer-intel-rating-label">
                        <strong>{item.rating}</strong>
                        <Star size={13} fill="#f5a044" color="#f5a044" />
                      </div>

                      <div
                        className="customer-intel-rating-track"
                        role="progressbar"
                        aria-label={`${item.rating} star reviews`}
                        aria-valuenow={percentage}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <div
                          className="customer-intel-rating-fill"
                          style={{ width: `${percentage}%` }}
                        />
                      </div>

                      <strong className="customer-intel-rating-count">
                        {numberFormat(item.review_count)}
                      </strong>

                      <span className="customer-intel-rating-percent">
                        {percentage.toFixed(2)}%
                      </span>
                    </div>
                  );
                })}
              </div>

              <div className="customer-intel-rating-total">
                <span>Total rated feedback</span>
                <strong>{numberFormat(summary.total_reviews)}</strong>
              </div>
            </article>
          </section>


          <article className="customer-intel-panel customer-intel-channel-panel">
            <div className="customer-intel-panel-heading">
              <div>
                <h2>Feedback by channel</h2>
                <p>
                  Review volume and average star rating for each recorded
                  channel
                </p>
              </div>
              <Users size={19} className="customer-intel-heading-icon" />
            </div>

            {channelData.length === 0 ? (
              <div className="customer-intel-small-empty">
                No feedback channel information is available for this period.
              </div>
            ) : (
              <div className="customer-intel-channel-content">
                <div className="customer-intel-channel-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={channelData}
                      layout="vertical"
                      margin={{ top: 5, right: 24, left: 8, bottom: 5 }}
                    >
                      <CartesianGrid
                        stroke="#252b37"
                        strokeDasharray="4 5"
                        horizontal={false}
                      />

                      <XAxis
                        type="number"
                        allowDecimals={false}
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#858d9c", fontSize: 10 }}
                      />

                      <YAxis
                        type="category"
                        dataKey="channel"
                        width={100}
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "#aeb7c6", fontSize: 10 }}
                      />

                      <Tooltip
                        contentStyle={{
                          background: "#171c27",
                          border: "1px solid #303747",
                          borderRadius: "10px",
                        }}
                        formatter={(value) => [
                          numberFormat(Number(value ?? 0)),
                          "Reviews",
                        ]}
                      />

                      <Bar
                        dataKey="review_count"
                        name="Reviews"
                        fill="#e88845"
                        radius={[0, 6, 6, 0]}
                        barSize={23}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="customer-intel-channel-details">
                  {channelData.map((channel) => (
                    <div
                      className="customer-intel-channel-detail"
                      key={channel.channel}
                    >
                      <div>
                        <strong>{channel.channel}</strong>
                        <span>
                          {numberFormat(channel.review_count)} reviews
                        </span>
                      </div>
                      <strong className="customer-intel-channel-average">
                        {channel.average_rating.toFixed(2)} / 5
                      </strong>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </article>


          <article className="customer-intel-panel customer-intel-recent-panel">
            <div className="customer-intel-panel-heading">
              <div>
                <h2>Recent customer reviews</h2>
                <p>
                  Latest imported review records, ordered by submission date
                </p>
              </div>
              <span className="customer-intel-panel-tag">REAL DATA</span>
            </div>

            {summary.recent_reviews.length === 0 ? (
              <div className="customer-intel-small-empty">
                No customer reviews are available for this reporting period.
              </div>
            ) : (
              <div className="customer-intel-review-list">
                {summary.recent_reviews.map((review) => (
                  <article
                    className="customer-intel-review"
                    key={review.feedback_id}
                  >
                    <div className="customer-intel-review-top">
                      <div>
                        <strong>{review.feedback_id}</strong>
                        <span>{formatDateTime(review.submitted_at)}</span>
                      </div>

                      <div className="customer-intel-review-rating">
                        <RatingStars rating={review.rating} size={14} />
                        <strong>{review.rating}.0</strong>
                      </div>
                    </div>

                    <p>{review.review_text}</p>

                    <div className="customer-intel-review-meta">
                      <span>
                        {review.channel?.trim() || "Unspecified channel"}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </article>


          <p className="customer-intel-footnote">
            Analytics are calculated from imported customer feedback for{" "}
            <strong>{activeBusiness.name}</strong>. Average rating and rating
            distribution use the recorded 1–5 star scores. These scores are
            not presented as AI-generated sentiment classifications.
          </p>
        </>
      ) : (
        <div className="customer-intel-empty">
          Customer analytics could not be loaded.
        </div>
      )}
    </section>
  );
}
