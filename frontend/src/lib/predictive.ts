import { api } from "./api";
import type { ProductAvailabilitySummary } from "./productAvailability";

export interface CoverageRange {
  start_date: string;
  end_date: string;
}

export interface SalesCoverageSummary {
  business_id: string;
  business_timezone: string;
  requested_start_date: string;
  requested_end_date: string;
  is_complete: boolean;
  active_declaration_count: number;
  declarations_used_count: number;
  timezone_mismatch_count: number;
  covered_ranges: CoverageRange[];
  missing_ranges: CoverageRange[];
}

export interface PredictiveReadiness {
  business_id: string;
  business_timezone: string;
  evaluated_at: string;
  lookback_days: number;
  period_start: string;
  period_end: string;
  minimum_history_days: number;
  recommended_history_days: number;
  sales_coverage: SalesCoverageSummary;
  availability_summary: ProductAvailabilitySummary;
  sales_transaction_count: number;
  sales_days_with_transactions: number;
  products_with_sales: number;
  historical_revenue: string;
  historical_units_sold: string;
  catalogue_product_count: number;
  products_with_inventory_snapshot: number;
  products_without_inventory_snapshot: number;
  latest_inventory_snapshot_date: string | null;
  stale_inventory_product_count: number;
  products_missing_supplier_lead_time: number;
  products_missing_reorder_level: number;
  revenue_forecast_ready: boolean;
  observed_product_sales_forecast_ready: boolean;
  stockout_adjusted_demand_ready: boolean;
  reorder_recommendations_ready: boolean;
  blockers: string[];
  capability_limitations: string[];
  warnings: string[];
}

export interface ForecastPoint {
  forecast_date: string;
  predicted_value: string;
}

export interface ForecastModelMetrics {
  mae: string;
  wape_percent: string | null;
}

export interface ForecastMetric {
  metric: "daily_revenue" | "daily_observed_units";
  model_name: "seasonal_naive_7" | "moving_average_7";
  horizon_days: number;
  history_days: number;
  backtest_days: number;
  backtest_mae: string;
  backtest_wape_percent: string | null;
  model_comparison: Record<string, ForecastModelMetrics>;
  forecast_points: ForecastPoint[];
}

export interface ObservedProductForecast {
  sku: string;
  product_name: string;
  forecast: ForecastMetric;
}

export interface PredictiveForecast {
  business_id: string;
  business_timezone: string;
  generated_at: string;
  lookback_days: number;
  horizon_days: number;
  period_start: string;
  period_end: string;
  forecast_status: "ready" | "insufficient_data";
  readiness: PredictiveReadiness;
  revenue_forecast: ForecastMetric | null;
  observed_sales_forecasts: ObservedProductForecast[];
  product_forecasts_truncated: boolean;
}

export interface PredictiveFilters {
  lookback_days: number;
  horizon_days?: number;
  product_limit?: number;
}

export async function getPredictiveReadiness(
  businessId: string,
  lookbackDays = 90,
  signal?: AbortSignal,
): Promise<PredictiveReadiness> {
  const response = await api.get<PredictiveReadiness>(
    `/businesses/${businessId}/predictive/readiness`,
    {
      params: { lookback_days: lookbackDays },
      signal,
    },
  );

  return response.data;
}

export async function getPredictiveForecast(
  businessId: string,
  filters: PredictiveFilters,
  signal?: AbortSignal,
): Promise<PredictiveForecast> {
  const response = await api.get<PredictiveForecast>(
    `/businesses/${businessId}/predictive/forecast`,
    {
      params: {
        lookback_days: filters.lookback_days,
        horizon_days: filters.horizon_days ?? 7,
        product_limit: filters.product_limit ?? 20,
      },
      signal,
    },
  );

  return response.data;
}
