import { api } from "./api";

export type DatasetType = "products" | "sales" | "inventory" | "availability" | "feedback";

export interface ImportIssue {
  row_number: number | null;
  column_name: string | null;
  severity: string;
  issue_code: string;
  message: string;
}

export interface ImportPreviewRow {
  source_row_number: number;
  data: Record<string, unknown>;
  has_errors: boolean;
}

export interface ImportBatchSummary {
  id: string;
  dataset_type: DatasetType;
  original_filename: string;
  file_size_bytes: number;
  status: string;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  created_at: string;
  imported_at: string | null;
}

export interface ImportBatchRead extends ImportBatchSummary {
  file_sha256: string;
  headers: string[];
  error_count: number;
  warning_count: number;
  issues_truncated: boolean;
  can_import: boolean;
  issues: ImportIssue[];
  preview_rows: ImportPreviewRow[];
}

export interface ImportBatchDetail extends ImportBatchSummary {
  file_sha256: string;
  error_count: number;
  warning_count: number;
  issues: ImportIssue[];
}

export interface ImportConfirmation {
  id: string;
  dataset_type: DatasetType;
  status: string;
  imported_rows: number;
  imported_at: string;
}

function importsPath(businessId: string): string {
  return `/businesses/${businessId}/imports`;
}

export async function uploadImport(
  businessId: string,
  datasetType: DatasetType,
  file: File,
): Promise<ImportBatchRead> {
  const formData = new FormData();
  formData.append("dataset_type", datasetType);
  formData.append("file", file);

  const response = await api.post<ImportBatchRead>(
    importsPath(businessId),
    formData,
  );

  return response.data;
}

export async function confirmImport(
  businessId: string,
  batchId: string,
): Promise<ImportConfirmation> {
  const response = await api.post<ImportConfirmation>(
    `${importsPath(businessId)}/${batchId}/confirm`,
  );

  return response.data;
}

export async function listImports(
  businessId: string,
  limit = 50,
): Promise<ImportBatchSummary[]> {
  const response = await api.get<ImportBatchSummary[]>(
    importsPath(businessId),
    { params: { limit } },
  );

  return response.data;
}

export async function getImportDetails(
  businessId: string,
  batchId: string,
): Promise<ImportBatchDetail> {
  const response = await api.get<ImportBatchDetail>(
    `${importsPath(businessId)}/${batchId}`,
  );

  return response.data;
}
