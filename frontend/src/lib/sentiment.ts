import { api } from "./api";

export type SentimentLabel = "positive" | "neutral" | "negative" | "mixed";
export type AspectSentiment = "positive" | "neutral" | "negative";
export type ConfidenceLevel = "low" | "medium" | "high";

export interface SentimentAspect {
  aspect: string;
  sentiment: AspectSentiment;
  evidence: string;
}

export interface SentimentDistribution {
  sentiment: SentimentLabel;
  review_count: number;
  percentage: number;
}

export interface SentimentAspectSummary {
  aspect: string;
  mention_count: number;
  positive_count: number;
  neutral_count: number;
  negative_count: number;
}

export interface SentimentAnalysis {
  feedback_id: string;
  submitted_at: string;
  review_text: string;
  overall_sentiment: SentimentLabel;
  confidence_level: ConfidenceLevel;
  aspects: SentimentAspect[];
  main_complaint: string | null;
  main_appreciation: string | null;
  explanation: string;
  explanation_source: "model" | "evidence_summary";
  model_name: string;
  analyzed_at: string;
}

export interface SentimentSummary {
  business_id: string;
  total_reviews: number;
  analyzed_reviews: number;
  pending_reviews: number;
  sentiment_distribution: SentimentDistribution[];
  aspect_summary: SentimentAspectSummary[];
  recent_analyses: SentimentAnalysis[];
}

export interface SentimentBatchResult {
  business_id: string;
  requested_limit: number;
  analyzed_count: number;
  cached_count: number;
  remaining_count: number;
  results: SentimentAnalysis[];
}

export async function getSentimentSummary(
  businessId: string,
  signal?: AbortSignal,
): Promise<SentimentSummary> {
  const response = await api.get<SentimentSummary>(
    `/businesses/${businessId}/sentiment/summary`,
    { signal },
  );

  return response.data;
}

export async function analyzeSentimentBatch(
  businessId: string,
  limit = 10,
): Promise<SentimentBatchResult> {
  const response = await api.post<SentimentBatchResult>(
    `/businesses/${businessId}/sentiment/analyze`,
    null,
    {
      params: { limit },
      timeout: 300000,
    },
  );

  return response.data;
}
