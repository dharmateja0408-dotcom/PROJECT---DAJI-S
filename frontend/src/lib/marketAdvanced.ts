import { api } from "./api";

export type MarketPriceDirection = "increasing" | "decreasing" | "unchanged";
export type MarketPositionSignal =
  | "local_price_below_competitor_median"
  | "local_price_above_competitor_median"
  | "price_parity_with_competitor_median"
  | "insufficient_competitor_coverage";

export interface MarketCoverageMetrics {
  analyzed_active_mappings: number;
  total_active_mappings: number;
  mappings_with_verified_observation: number;
  mappings_with_current_comparable_price: number;
  mappings_missing_verified_observation: number;
  mappings_with_incompatible_latest_price: number;
  mappings_with_stale_latest_price: number;
  verified_observations_in_window: number;
  unverified_observations_in_window: number;
  rejected_observations_in_window: number;
  verified_mapping_coverage_percent: string;
  current_comparable_mapping_coverage_percent: string;
  mappings_truncated: boolean;
}

export interface MarketPriceMovement {
  mapping_id: string;
  competitor_id: string;
  competitor_name: string;
  local_sku: string;
  product_name: string;
  local_selling_price: string;
  currency_code: string;
  price_unit: string;
  observation_count: number;
  first_observed_at: string;
  first_observed_price: string;
  latest_observed_at: string;
  latest_observed_price: string;
  price_change_amount: string;
  price_change_percent: string;
  minimum_observed_price: string;
  maximum_observed_price: string;
  average_observed_price: string;
  volatility_percent: string;
  price_direction: MarketPriceDirection;
  promotion_observation_count: number;
  is_stale: boolean;
}

export interface MarketPromotionPattern {
  mapping_id: string;
  competitor_id: string;
  competitor_name: string;
  local_sku: string;
  product_name: string;
  currency_code: string;
  price_unit: string;
  verified_observation_count: number;
  promotion_observation_count: number;
  promotion_observation_rate_percent: string;
  distinct_promotion_dates: number;
  first_promotion_at: string;
  latest_promotion_at: string;
}

export interface MarketProductOpportunity {
  local_sku: string;
  product_name: string;
  local_selling_price: string;
  currency_code: string;
  price_unit: string;
  comparable_competitor_count: number;
  median_competitor_price: string | null;
  minimum_competitor_price: string | null;
  maximum_competitor_price: string | null;
  local_minus_median_amount: string | null;
  local_minus_median_percent: string | null;
  signal: MarketPositionSignal;
}

export interface MarketAdvancedInsights {
  business_id: string;
  generated_at: string;
  window_days: number;
  window_start: string;
  stale_after_days: number;
  local_currency_code: string;
  coverage: MarketCoverageMetrics;
  price_movements: MarketPriceMovement[];
  promotion_patterns: MarketPromotionPattern[];
  product_opportunities: MarketProductOpportunity[];
  analysis_notes: string[];
  observations_truncated: boolean;
}

export async function getMarketAdvancedInsights(
  businessId: string,
  windowDays = 90,
  signal?: AbortSignal,
): Promise<MarketAdvancedInsights> {
  const response = await api.get<MarketAdvancedInsights>(
    `/businesses/${businessId}/market/analytics/advanced-insights`,
    { params: { window_days: windowDays, stale_after_days: 7 }, signal },
  );
  return response.data;
}
