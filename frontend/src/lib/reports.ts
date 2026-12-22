import { api } from "./api";

export interface ReportQualitySource {
  status: string;
  reasons: string[];
}

export interface ReportDailySales {
  sale_date: string;
  revenue: string;
  line_count: number;
}

export interface ReportTopProduct {
  sku: string;
  product_name: string;
  category: string | null;
  units_sold: string;
  revenue: string;
  line_count: number;
}

export interface ReportInventoryProduct {
  sku: string;
  product_name: string;
  category: string | null;
  snapshot_date: string;
  quantity_on_hand: string;
  reorder_level: string | null;
  unit_cost: string | null;
  inventory_value: string | null;
  stock_status: string;
}

export interface ReportRecommendation {
  recommendation_id: string;
  rule_id: string;
  category: string;
  priority: string;
  title: string;
  summary: string;
  recommended_action: string;
  evidence: Array<Record<string, unknown>>;
  limitations: string[];
}

export interface BusinessIntelligenceReport {
  report_version: string;
  generated_at: string;
  context: {
    business_id: string;
    business_name: string;
    business_type: string;
    generated_at: string;
    period: {
      start_date: string;
      end_date: string;
      timezone: string;
      lookback_days: number;
    };
    data_quality: {
      overall_status: string;
      sales: ReportQualitySource;
      inventory: ReportQualitySource;
      customer: ReportQualitySource;
      sentiment: ReportQualitySource;
      availability: ReportQualitySource;
      predictive: ReportQualitySource;
      market: ReportQualitySource;
    };
    sales: {
      total_revenue: string;
      transaction_count: number;
      average_order_value: string;
      units_sold: string;
      daily_sales: ReportDailySales[];
      top_products: ReportTopProduct[];
    };
    inventory: {
      inventory_safety?: { status: string; reason: string };
      product_count: number;
      products_without_snapshot: number;
      total_units: string | null;
      low_stock_count: number | null;
      out_of_stock_count: number | null;
      total_inventory_value: string | null;
      products: ReportInventoryProduct[];
      products_truncated: boolean;
    };
    customer: {
      total_reviews: number;
      average_rating: string | null;
      rating_distribution: Array<{ rating: number; review_count: number; percentage: string }>;
      channel_breakdown: Array<{ channel: string; review_count: number; average_rating: string | null }>;
    };
    availability: Record<string, unknown> & {
      products?: Array<Record<string, unknown>>;
    };
    sentiment: {
      total_reviews: number;
      analyzed_reviews: number;
      pending_reviews: number;
      sentiment_distribution: Array<Record<string, unknown>>;
      aspect_summary: Array<Record<string, unknown>>;
    };
    market: Record<string, unknown> & {
      coverage?: Record<string, unknown>;
      product_opportunities?: Array<Record<string, unknown>>;
    };
    predictive: {
      forecast_status: string;
      revenue_forecast: Record<string, unknown> | null;
      observed_sales_forecasts: Array<Record<string, unknown>>;
      readiness: Record<string, unknown>;
    };
  };
  recommendations: {
    recommendation_count: number;
    recommendations: ReportRecommendation[];
    validation: {
      status: string;
      input_count: number;
      validated_count: number;
      suppressed_count: number;
      duplicate_count: number;
      warnings: string[];
    };
  };
}

export async function generateBusinessIntelligenceReport(
  businessId: string,
  lookbackDays: number,
  horizonDays = 7
): Promise<BusinessIntelligenceReport> {
  const response = await api.get<BusinessIntelligenceReport>(
    `/businesses/${businessId}/reports/business-intelligence`,
    { params: { lookback_days: lookbackDays, horizon_days: horizonDays }, timeout: 60_000 }
  );
  return response.data;
}
