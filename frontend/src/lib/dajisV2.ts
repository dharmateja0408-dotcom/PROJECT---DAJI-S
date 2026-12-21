import { api } from "./api";

export interface ConnectorSpec {
  connector_key: string;
  name: string;
  category: string;
  auth_type: string;
  is_commercial: boolean;
  requires_external_credentials: boolean;
  supported_entities: string[];
  description: string;
  required_fields: string[];
  default_field_mapping: Record<string, string>;
  setup_docs: string;
}

export interface IntegrationConnection {
  id: string;
  connector_key: string;
  connector_name: string;
  display_name: string;
  category: string;
  status: string;
  auth_type: string;
  credential_hint: string | null;
  has_credentials: boolean;
  is_verified: boolean;
  is_commercial: boolean;
  sync_schedule_minutes: number | null;
  last_verified_at: string | null;
  last_sync_at: string | null;
  last_success_at: string | null;
  data_freshness_at: string | null;
  last_error: string | null;
  field_mapping_json: Record<string, string>;
}

export interface SyncJob {
  id: string;
  connection_id: string;
  job_type: string;
  status: string;
  records_received: number;
  records_imported: number;
  records_skipped_duplicate: number;
  records_failed: number;
  error_message: string | null;
  created_at: string;
}

export async function getConnectors(businessId: string) {
  const { data } = await api.get<{ connectors: ConnectorSpec[] }>(`/businesses/${businessId}/integrations/connectors`);
  return data.connectors;
}
export async function getConnections(businessId: string) {
  const { data } = await api.get<{ connections: IntegrationConnection[] }>(`/businesses/${businessId}/integrations/connections`);
  return data.connections;
}
export async function createConnection(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post<IntegrationConnection>(`/businesses/${businessId}/integrations/connections`, payload);
  return data;
}
export async function testConnection(businessId: string, connectionId: string) {
  const { data } = await api.post(`/businesses/${businessId}/integrations/connections/${connectionId}/test`);
  return data;
}
export async function syncConnection(businessId: string, connectionId: string) {
  const { data } = await api.post<SyncJob>(`/businesses/${businessId}/integrations/connections/${connectionId}/sync`);
  return data;
}
export async function getSyncJobs(businessId: string) {
  const { data } = await api.get<{ jobs: SyncJob[] }>(`/businesses/${businessId}/integrations/sync-jobs`);
  return data.jobs;
}
export async function getIntegrationsHealth(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/integrations/health`);
  return data;
}

// Upgrade 2: Advanced Inventory
export async function getAdvancedInventory(businessId: string, lookbackDays = 30) {
  const { data } = await api.get(`/businesses/${businessId}/inventory/intelligence`, { params: { lookback_days: lookbackDays } });
  return data;
}
export async function getSuppliers(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/inventory/suppliers`);
  return data.suppliers;
}
export async function createSupplier(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/inventory/suppliers`, payload);
  return data;
}
export async function getPurchaseOrders(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/inventory/purchase-orders`);
  return data.purchase_orders;
}
export async function createPurchaseOrder(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/inventory/purchase-orders`, payload);
  return data;
}

// Upgrade 3: Advanced Forecasting
export async function getAdvancedForecast(
  businessId: string,
  params: { scope?: string; sku?: string; category?: string; lookback_days?: number; horizon_days?: number; granularity?: string } = {}
) {
  const { data } = await api.get(`/businesses/${businessId}/predictive/advanced-forecast`, { params });
  return data;
}

// Upgrade 5: Customer Intelligence 2.0
export async function getCustomerIntelligenceV2(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/customers/intelligence-v2`);
  return data;
}

// Upgrade 11: Pricing Intelligence
export async function getPricingIntelligence(businessId: string, targetMarginPct = 20) {
  const { data } = await api.get(`/businesses/${businessId}/pricing/intelligence`, { params: { target_margin_pct: targetMarginPct } });
  return data;
}
export async function simulatePricingScenario(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/pricing/scenarios`, payload);
  return data;
}
export async function getPricingScenarios(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/pricing/scenarios`);
  return data.scenarios;
}
export async function decidePricingScenario(businessId: string, scenarioId: string, decision: "approved" | "rejected" | "archived", note?: string) {
  const { data } = await api.post(`/businesses/${businessId}/pricing/scenarios/${scenarioId}/decision`, { decision, note });
  return data;
}

// Section 4: Competitor Discovery
export async function searchCompetitors(businessId: string, payload: { city: string; business_type: string; radius_meters?: number }) {
  const { data } = await api.post(`/businesses/${businessId}/market/discovery/search`, payload);
  return data;
}
export async function addCompetitorCandidate(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/market/discovery/candidates`, payload);
  return data;
}
export async function getCompetitorCandidates(businessId: string, status?: string) {
  const { data } = await api.get(`/businesses/${businessId}/market/discovery/candidates`, { params: status ? { status } : {} });
  return data.candidates;
}
export async function reviewCompetitorCandidate(businessId: string, candidateId: string, decision: "approved" | "rejected" | "paused", note?: string) {
  const { data } = await api.post(`/businesses/${businessId}/market/discovery/candidates/${candidateId}/review`, { decision, note });
  return data;
}
export async function createProductMatch(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/market/discovery/matches`, payload);
  return data;
}
export async function getCompetitorComparisons(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/market/discovery/comparisons`);
  return data.comparisons;
}

// Upgrades 6 & 10: Alerts, Monitoring, Briefings
export async function getAlerts(businessId: string, params: { status?: string; severity?: string } = {}) {
  const { data } = await api.get(`/businesses/${businessId}/alerts`, { params });
  return data;
}
export async function evaluateAlerts(businessId: string) {
  const { data } = await api.post(`/businesses/${businessId}/alerts/evaluate`);
  return data;
}
export async function updateAlertStatus(businessId: string, alertId: string, status: string, note?: string) {
  const { data } = await api.patch(`/businesses/${businessId}/alerts/${alertId}`, { status, note });
  return data;
}
export async function getAlertRules(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/alerts/rules`);
  return data.rules;
}
export async function updateAlertRule(businessId: string, ruleKey: string, payload: { enabled?: boolean; severity?: string; threshold_value?: number }) {
  const { data } = await api.patch(`/businesses/${businessId}/alerts/rules/${ruleKey}`, payload);
  return data;
}
export async function getAlertPreferences(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/alerts/preferences`);
  return data;
}
export async function saveAlertPreferences(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.put(`/businesses/${businessId}/alerts/preferences`, payload);
  return data;
}
export async function getMonitoringStatus(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/monitoring/status`);
  return data;
}
export async function triggerMonitoringRun(businessId: string, generateBriefing = true) {
  const { data } = await api.post(`/businesses/${businessId}/monitoring/run`, null, { params: { generate_briefing: generateBriefing } });
  return data;
}
export async function getMonitoringRuns(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/monitoring/runs`);
  return data.runs;
}
export async function getBriefings(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/briefings`);
  return data.briefings;
}
export async function generateBriefing(businessId: string) {
  const { data } = await api.post(`/businesses/${businessId}/briefings/generate`);
  return data;
}

// Upgrades 4, 8, 9: Advisor 2.0, Collaboration, Voice
export async function askAdvisorV2(businessId: string, question: string, skuHint?: string) {
  const { data } = await api.post(`/businesses/${businessId}/advisor/ask`, { question, sku_hint: skuHint || undefined });
  return data;
}
export async function getSpecialists(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/collaboration/specialists`);
  return data.specialists;
}
export async function runCollaboration(businessId: string, question: string) {
  const { data } = await api.post(`/businesses/${businessId}/collaboration/runs`, { question });
  return data;
}
export async function getCollaborationRuns(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/collaboration/runs`);
  return data.runs;
}
export async function getCollaborationRunDetail(businessId: string, runId: string) {
  const { data } = await api.get(`/businesses/${businessId}/collaboration/runs/${runId}`);
  return data;
}
export async function sendVoiceQuery(businessId: string, payload: { transcript_text: string; language_code: "en" | "te" | "hi" | "auto"; duration_ms?: number }) {
  const { data } = await api.post(`/businesses/${businessId}/voice/query`, payload);
  return data;
}
export async function getVoiceSessions(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/voice/sessions`);
  return data.sessions;
}

// Upgrade 7: Organization, Stores, Audit, Backups
export async function getStores(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/stores`);
  return data.stores;
}
export async function createStore(businessId: string, payload: Record<string, unknown>) {
  const { data } = await api.post(`/businesses/${businessId}/stores`, payload);
  return data;
}
export async function getBranchComparison(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/stores/comparison`);
  return data;
}
export async function getAuditLogs(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/audit-logs`);
  return data.logs;
}
export async function getBackups(businessId: string) {
  const { data } = await api.get(`/businesses/${businessId}/backups`);
  return data.backups;
}
export async function createBackup(businessId: string) {
  const { data } = await api.post(`/businesses/${businessId}/backups`);
  return data;
}
export async function verifyBackup(businessId: string, backupId: string) {
  const { data } = await api.post(`/businesses/${businessId}/backups/${backupId}/verify`);
  return data;
}
export async function restoreBackup(businessId: string, backupId: string, dryRun = true) {
  const { data } = await api.post(`/businesses/${businessId}/backups/${backupId}/restore`, { dry_run: dryRun });
  return data;
}
