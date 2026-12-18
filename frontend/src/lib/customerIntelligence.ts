import { api } from "./api";

export interface RatingDistribution {
  rating: number;
  review_count: number;
  percentage: string;
}

export interface DailyFeedback {
  feedback_date: string;
  review_count: number;
  average_rating: string;
}

export interface ChannelFeedback {
  channel: string;
  review_count: number;
  average_rating: string;
}

export interface RecentFeedback {
  feedback_id: string;
  submitted_at: string;
  rating: number;
  review_text: string;
  channel: string | null;
}

export interface CustomerIntelligenceSummary {
  business_id: string;
  timezone: string;
  start_date: string | null;
  end_date: string | null;
  total_reviews: number;
  average_rating: string | null;
  rating_distribution: RatingDistribution[];
  daily_feedback: DailyFeedback[];
  channel_breakdown: ChannelFeedback[];
  recent_reviews: RecentFeedback[];
}

export interface CustomerFeedbackFilters {
  start_date?: string;
  end_date?: string;
  recent_limit?: number;
}

export async function getCustomerIntelligenceSummary(
  businessId: string,
  filters: CustomerFeedbackFilters = {},
  signal?: AbortSignal,
): Promise<CustomerIntelligenceSummary> {
  const params: CustomerFeedbackFilters = {};

  if (filters.start_date) {
    params.start_date = filters.start_date;
  }

  if (filters.end_date) {
    params.end_date = filters.end_date;
  }

  if (filters.recent_limit) {
    params.recent_limit = filters.recent_limit;
  }

  const response = await api.get<CustomerIntelligenceSummary>(
    `/businesses/${businessId}/customers/feedback/summary`,
    {
      params,
      signal,
    },
  );

  return response.data;
}
