import { api } from "./api";

export type StockStatus =
  | "out_of_stock"
  | "low_stock"
  | "reorder_level_unset"
  | "healthy";

export type UnitCostSource = "snapshot" | "product_catalog" | null;

export interface InventoryProduct {
  sku: string;
  product_name: string;
  category: string | null;
  snapshot_date: string;
  quantity_on_hand: string;
  reorder_level: string | null;
  unit_cost: string | null;
  unit_cost_source: UnitCostSource;
  inventory_value: string | null;
  stock_status: StockStatus;
}

export interface InventorySummary {
  business_id: string;
  latest_snapshot_date: string | null;
  oldest_snapshot_date: string | null;
  product_count: number;
  products_without_snapshot: number;
  total_units: string;
  low_stock_count: number;
  out_of_stock_count: number;
  reorder_level_unset_count: number;
  total_inventory_value: string;
  unvalued_product_count: number;
  products_truncated: boolean;
  products: InventoryProduct[];
}

export async function getInventorySummary(
  businessId: string,
  productLimit = 50,
  signal?: AbortSignal,
): Promise<InventorySummary> {
  const response = await api.get<InventorySummary>(
    `/businesses/${businessId}/inventory/summary`,
    {
      params: { product_limit: productLimit },
      signal,
    },
  );

  return response.data;
}
