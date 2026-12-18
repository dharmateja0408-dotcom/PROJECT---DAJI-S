import { api } from "./api";

export interface SalesCoverageDeclaration {
  id: string;
  business_id: string;
  start_date: string;
  end_date: string;
  business_timezone: string;
  declared_by_user_id: string | null;
  declared_at: string;
  declaration_note: string | null;
  revoked_by_user_id: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
}

export interface SalesCoverageCreateInput {
  start_date: string;
  end_date: string;
  declaration_note?: string;
}

export async function getSalesCoverageDeclarations(
  businessId: string,
  signal?: AbortSignal,
): Promise<SalesCoverageDeclaration[]> {
  const response = await api.get<SalesCoverageDeclaration[]>(
    `/businesses/${businessId}/sales/coverage`,
    { signal },
  );

  return response.data;
}

export async function createSalesCoverageDeclaration(
  businessId: string,
  payload: SalesCoverageCreateInput,
): Promise<SalesCoverageDeclaration> {
  const response = await api.post<SalesCoverageDeclaration>(
    `/businesses/${businessId}/sales/coverage`,
    payload,
  );

  return response.data;
}

export async function revokeSalesCoverageDeclaration(
  businessId: string,
  declarationId: string,
  reason: string,
): Promise<SalesCoverageDeclaration> {
  const response = await api.post<SalesCoverageDeclaration>(
    `/businesses/${businessId}/sales/coverage/${declarationId}/revoke`,
    { reason },
  );

  return response.data;
}
