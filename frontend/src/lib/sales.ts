import { api } from "./api";

export interface DailySales {
  sale_date: string;
  revenue: string;
  line_count: number;
}

export interface TopProduct {
  sku: string;
  product_name: string;
  category: string | null;
  units_sold: string;
  revenue: string;
  line_count: number;
}

export interface RecentTransaction {
  transaction_id: string;
  transaction_date: string;
  amount: string;
  line_items: number;
  units_sold: string;
}

export interface SalesSummary {
  business_id: string;
  timezone: string;
  start_date: string | null;
  end_date: string | null;
  total_revenue: string;
  transaction_count: number;
  average_order_value: string;
  units_sold: string;
  daily_sales: DailySales[];
  top_products: TopProduct[];
  recent_transactions: RecentTransaction[];
}

export interface SalesFilters {
  start_date?: string;
  end_date?: string;
}

export async function getSalesSummary(
  businessId: string,
  filters: SalesFilters = {},
  signal?: AbortSignal,
): Promise<SalesSummary> {
  const params: SalesFilters = {};

  if (filters.start_date) {
    params.start_date = filters.start_date;
  }

  if (filters.end_date) {
    params.end_date = filters.end_date;
  }

  const response = await api.get<SalesSummary>(
    `/businesses/${businessId}/sales/summary`,
    {
      params,
      signal,
    },
  );

  return response.data;
}
