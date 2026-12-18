import { api } from "./api";

export type AvailabilityNumber = number | string;

export interface ProductAvailabilityProduct {
  sku: string;
  product_name: string;
  category: string | null;
  evidence_days: number;
  complete_observation_days: number;
  partial_observation_days: number;
  unknown_calendar_days: number;
  full_stockout_days: number;
  partial_stockout_days: number;
  complete_no_stockout_days: number;
  observed_minutes: number;
  available_minutes: number;
  observed_unavailable_minutes: number;
  complete_observation_unavailable_minutes: number;
  evidence_coverage_percent: AvailabilityNumber;
  complete_observation_coverage_percent: AvailabilityNumber;
  observed_availability_percent: AvailabilityNumber | null;
}

export interface ProductAvailabilitySummary {
  business_id: string;
  requested_start_date: string;
  requested_end_date: string;
  calendar_days: number;
  catalogue_product_count: number;
  product_day_slots: number;
  products_with_evidence: number;
  products_without_evidence: number;
  evidence_product_days: number;
  complete_observation_product_days: number;
  partial_observation_product_days: number;
  unknown_product_days: number;
  full_stockout_product_days: number;
  partial_stockout_product_days: number;
  complete_no_stockout_product_days: number;
  observed_minutes: number;
  available_minutes: number;
  observed_unavailable_minutes: number;
  complete_observation_unavailable_minutes: number;
  evidence_coverage_percent: AvailabilityNumber;
  complete_observation_coverage_percent: AvailabilityNumber;
  observed_availability_percent: AvailabilityNumber | null;
  products_returned: number;
  products_truncated: number;
  products: ProductAvailabilityProduct[];
}

export interface ProductAvailabilityFilters {
  start_date: string;
  end_date: string;
  product_limit?: number;
}

export async function getProductAvailabilitySummary(
  businessId: string,
  filters: ProductAvailabilityFilters,
  signal?: AbortSignal,
): Promise<ProductAvailabilitySummary> {
  const response = await api.get<ProductAvailabilitySummary>(
    `/businesses/${businessId}/availability/summary`,
    {
      params: {
        start_date: filters.start_date,
        end_date: filters.end_date,
        product_limit: filters.product_limit ?? 50,
      },
      signal,
    },
  );

  return response.data;
}
