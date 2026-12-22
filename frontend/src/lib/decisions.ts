import { api } from "./api";

export type DecisionPriority = "high" | "medium" | "low";

export type DecisionCategory =
  | "inventory"
  | "availability"
  | "sales"
  | "customer_feedback"
  | "market";

export type DecisionLifecycleStatus =
  | "pending"
  | "accepted"
  | "dismissed"
  | "completed";

export type DecisionStatus = Exclude<DecisionLifecycleStatus, "pending">;

export interface DecisionEvidence {
  source: string;
  metric: string;
  observed_value: string;
  scope: string;
  observed_on: string | null;
  note: string | null;
}

export interface DecisionAffectedProduct {
  sku: string;
  product_name: string;
  snapshot_date: string | null;
  quantity_on_hand: string | null;
  reorder_level: string | null;
  full_stockout_days: number | null;
}

export interface DecisionRecommendation {
  recommendation_id: string;
  rule_id: string;
  category: DecisionCategory;
  priority: DecisionPriority;
  title: string;
  summary: string;
  recommended_action: string;
  evidence: DecisionEvidence[];
  affected_products: DecisionAffectedProduct[];
  limitations: string[];
  lifecycle_status: DecisionLifecycleStatus;
  lifecycle_updated_at: string | null;
  lifecycle_note: string | null;
}

export interface DecisionValidation {
  status: "passed" | "passed_with_suppressions" | "no_recommendations";
  input_count: number;
  validated_count: number;
  suppressed_count: number;
  duplicate_count: number;
  warnings: string[];
}

export interface DecisionRecommendationsResponse {
  business_id: string;
  business_name: string;
  generated_at: string;
  decision_period_start: string;
  decision_period_end: string;
  rule_engine_version: string;
  recommendation_count: number;
  recommendations: DecisionRecommendation[];
  validation: DecisionValidation;
}

export interface DecisionTrackingResponse {
  business_id: string;
  recommendation_id: string;
  rule_id: string;
  status: DecisionStatus;
  note: string | null;
  updated_at: string;
}

export interface DecisionStatusEvent {
  id: string;
  from_status: DecisionLifecycleStatus | null;
  to_status: DecisionStatus;
  actor_user_id: string | null;
  note: string | null;
  created_at: string;
}

export interface DecisionStatusHistoryResponse {
  business_id: string;
  recommendation_id: string;
  current_status: DecisionStatus;
  events: DecisionStatusEvent[];
}

export async function getDecisionRecommendations(
  businessId: string,
  lookbackDays = 90,
  horizonDays = 7,
): Promise<DecisionRecommendationsResponse> {
  const response = await api.get<DecisionRecommendationsResponse>(
    `/businesses/${businessId}/decisions/recommendations`,
    {
      params: {
        lookback_days: lookbackDays,
        horizon_days: horizonDays,
      },
    },
  );

  return response.data;
}

export async function updateDecisionStatus(
  businessId: string,
  recommendationId: string,
  status: DecisionStatus,
  lookbackDays = 90,
  horizonDays = 7,
): Promise<DecisionTrackingResponse> {
  const response = await api.post<DecisionTrackingResponse>(
    `/businesses/${businessId}/decisions/recommendations/${encodeURIComponent(recommendationId)}/status`,
    { status },
    {
      params: {
        lookback_days: lookbackDays,
        horizon_days: horizonDays,
      },
    },
  );

  return response.data;
}

export async function getDecisionHistory(
  businessId: string,
  recommendationId: string,
  lookbackDays = 90,
  horizonDays = 7,
): Promise<DecisionStatusHistoryResponse> {
  const response = await api.get<DecisionStatusHistoryResponse>(
    `/businesses/${businessId}/decisions/recommendations/${encodeURIComponent(recommendationId)}/history`,
    { params: { lookback_days: lookbackDays, horizon_days: horizonDays } },
  );

  return response.data;
}
