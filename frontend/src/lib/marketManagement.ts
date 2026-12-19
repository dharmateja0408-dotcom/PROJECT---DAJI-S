import { api } from "./api";

export type MarketSourceType =
  | "manual"
  | "csv_upload"
  | "public_api"
  | "licensed_feed"
  | "internal_reference";

export type MarketMatchMethod =
  | "manual"
  | "exact_sku"
  | "barcode"
  | "normalized_name";

export type MarketVerificationStatus = "unverified" | "verified" | "rejected";

export interface MarketCompetitorRecord {
  id: string;
  business_id: string;
  name: string;
  website_url: string | null;
  city: string | null;
  region: string | null;
  country_code: string;
  notes: string | null;
  is_active: boolean;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface MarketSourceRecord {
  id: string;
  business_id: string;
  name: string;
  source_type: MarketSourceType;
  source_url: string | null;
  terms_url: string | null;
  attribution_text: string | null;
  notes: string | null;
  is_active: boolean;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface MarketMappingRecord {
  id: string;
  business_id: string;
  competitor_id: string;
  local_sku: string;
  competitor_sku: string;
  competitor_product_name: string;
  match_method: MarketMatchMethod;
  notes: string | null;
  created_by_user_id: string | null;
  created_at: string;
}

export interface MarketObservationRecord {
  id: string;
  business_id: string;
  competitor_id: string;
  source_id: string;
  mapping_id: string;
  observed_at: string;
  captured_at: string;
  observed_price: string;
  currency_code: string;
  price_unit: string;
  is_promotion: boolean;
  promotion_description: string | null;
  source_reference_url: string | null;
  notes: string | null;
  verification_status: MarketVerificationStatus;
  verified_by_user_id: string | null;
  verified_at: string | null;
  verification_note: string | null;
  created_by_user_id: string | null;
}

export interface MarketCompetitorCreate {
  name: string;
  website_url?: string;
  city?: string;
  region?: string;
  country_code: string;
  notes?: string;
}

export interface MarketSourceCreate {
  name: string;
  source_type: MarketSourceType;
  source_url?: string;
  terms_url?: string;
  attribution_text?: string;
  notes?: string;
}

export interface MarketMappingCreate {
  competitor_id: string;
  local_sku: string;
  competitor_sku: string;
  competitor_product_name: string;
  match_method: MarketMatchMethod;
  notes?: string;
}

export interface MarketObservationCreate {
  mapping_id: string;
  source_id: string;
  observed_at: string;
  observed_price: string;
  currency_code: string;
  price_unit: string;
  is_promotion: boolean;
  promotion_description?: string;
  source_reference_url?: string;
  notes?: string;
}

export async function listMarketCompetitors(
  businessId: string,
  signal?: AbortSignal,
): Promise<MarketCompetitorRecord[]> {
  const response = await api.get<MarketCompetitorRecord[]>(
    `/businesses/${businessId}/market/competitors`,
    { params: { include_inactive: false }, signal },
  );
  return response.data;
}

export async function createMarketCompetitor(
  businessId: string,
  payload: MarketCompetitorCreate,
): Promise<MarketCompetitorRecord> {
  const response = await api.post<MarketCompetitorRecord>(
    `/businesses/${businessId}/market/competitors`,
    payload,
  );
  return response.data;
}

export async function listMarketSources(
  businessId: string,
  signal?: AbortSignal,
): Promise<MarketSourceRecord[]> {
  const response = await api.get<MarketSourceRecord[]>(
    `/businesses/${businessId}/market/sources`,
    { params: { include_inactive: false }, signal },
  );
  return response.data;
}

export async function createMarketSource(
  businessId: string,
  payload: MarketSourceCreate,
): Promise<MarketSourceRecord> {
  const response = await api.post<MarketSourceRecord>(
    `/businesses/${businessId}/market/sources`,
    payload,
  );
  return response.data;
}

export async function listMarketMappings(
  businessId: string,
  signal?: AbortSignal,
): Promise<MarketMappingRecord[]> {
  const response = await api.get<MarketMappingRecord[]>(
    `/businesses/${businessId}/market/mappings`,
    { signal },
  );
  return response.data;
}

export async function createMarketMapping(
  businessId: string,
  payload: MarketMappingCreate,
): Promise<MarketMappingRecord> {
  const response = await api.post<MarketMappingRecord>(
    `/businesses/${businessId}/market/mappings`,
    payload,
  );
  return response.data;
}

export async function listMarketObservations(
  businessId: string,
  signal?: AbortSignal,
): Promise<MarketObservationRecord[]> {
  const response = await api.get<MarketObservationRecord[]>(
    `/businesses/${businessId}/market/observations`,
    { params: { limit: 100, offset: 0 }, signal },
  );
  return response.data;
}

export async function createMarketObservation(
  businessId: string,
  payload: MarketObservationCreate,
): Promise<MarketObservationRecord> {
  const response = await api.post<MarketObservationRecord>(
    `/businesses/${businessId}/market/observations`,
    payload,
  );
  return response.data;
}

export async function verifyMarketObservation(
  businessId: string,
  observationId: string,
  status: "verified" | "rejected",
  note?: string,
): Promise<MarketObservationRecord> {
  const response = await api.post<MarketObservationRecord>(
    `/businesses/${businessId}/market/observations/${observationId}/verification`,
    { status, ...(note ? { note } : {}) },
  );
  return response.data;
}
