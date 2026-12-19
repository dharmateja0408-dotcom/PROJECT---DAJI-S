import { api } from "./api";

export type MarketComparisonStatus =
  | "comparable"
  | "no_verified_observation"
  | "currency_mismatch"
  | "unit_mismatch"
  | "local_price_not_positive";

export type MarketPricePosition =
  | "competitor_cheaper"
  | "same_price"
  | "competitor_more_expensive";

export interface MarketPriceComparisonItem {
  mapping_id: string;
  competitor_id: string;
  competitor_name: string;
  local_sku: string;
  product_name: string;
  local_selling_price: string;
  local_currency_code: string;
  local_price_unit: string;
  observation_id: string | null;
  observed_at: string | null;
  captured_at: string | null;
  competitor_price: string | null;
  competitor_currency_code: string | null;
  competitor_price_unit: string | null;
  source_id: string | null;
  source_name: string | null;
  is_promotion: boolean;
  promotion_description: string | null;
  comparison_status: MarketComparisonStatus;
  price_position: MarketPricePosition | null;
  price_difference_amount: string | null;
  price_difference_percent: string | null;
  is_stale: boolean | null;
  verified_observation_count: number;
  unverified_observation_count: number;
  rejected_observation_count: number;
}

export interface MarketPriceComparisonResponse {
  business_id: string;
  generated_at: string;
  local_currency_code: string;
  stale_after_days: number;
  total_mappings: number;
  returned_items_count: number;
  returned_comparable_count: number;
  returned_no_verified_observation_count: number;
  returned_incompatible_count: number;
  returned_stale_count: number;
  items: MarketPriceComparisonItem[];
}

export interface MarketPriceHistoryPoint {
  observation_id: string;
  observed_at: string;
  captured_at: string;
  observed_price: string;
  currency_code: string;
  price_unit: string;
  is_promotion: boolean;
  promotion_description: string | null;
  source_id: string;
  source_name: string | null;
  source_reference_url: string | null;
}

export interface MarketPriceHistoryResponse {
  business_id: string;
  mapping_id: string;
  competitor_id: string;
  competitor_name: string;
  local_sku: string;
  product_name: string;
  observations: MarketPriceHistoryPoint[];
}

export interface MarketPromotionItem {
  observation_id: string;
  mapping_id: string;
  competitor_id: string;
  competitor_name: string;
  local_sku: string;
  product_name: string;
  observed_at: string;
  observed_price: string;
  currency_code: string;
  price_unit: string;
  promotion_description: string;
  source_id: string;
  source_name: string | null;
  source_reference_url: string | null;
}

export interface MarketPromotionsResponse {
  business_id: string;
  total: number;
  items: MarketPromotionItem[];
}

export interface MarketComparisonFilters {
  sku?: string;
  stale_after_days?: number;
  limit?: number;
  offset?: number;
}

export interface MarketHistoryFilters {
  observed_from?: string;
  observed_to?: string;
  limit?: number;
}

export interface MarketPromotionFilters {
  observed_from?: string;
  observed_to?: string;
  limit?: number;
  offset?: number;
}

export async function getMarketPriceComparison(
  businessId: string,
  filters: MarketComparisonFilters = {},
  signal?: AbortSignal,
): Promise<MarketPriceComparisonResponse> {
  const response = await api.get<MarketPriceComparisonResponse>(
    `/businesses/${businessId}/market/analytics/price-comparison`,
    { params: filters, signal },
  );
  return response.data;
}

export async function getMarketPriceHistory(
  businessId: string,
  mappingId: string,
  filters: MarketHistoryFilters = {},
  signal?: AbortSignal,
): Promise<MarketPriceHistoryResponse> {
  const response = await api.get<MarketPriceHistoryResponse>(
    `/businesses/${businessId}/market/analytics/price-history`,
    { params: { mapping_id: mappingId, ...filters }, signal },
  );
  return response.data;
}

export async function getMarketPromotions(
  businessId: string,
  filters: MarketPromotionFilters = {},
  signal?: AbortSignal,
): Promise<MarketPromotionsResponse> {
  const response = await api.get<MarketPromotionsResponse>(
    `/businesses/${businessId}/market/analytics/promotions`,
    { params: filters, signal },
  );
  return response.data;
}
