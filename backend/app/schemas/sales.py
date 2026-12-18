from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class DailySalesRead(BaseModel):
    sale_date: date
    revenue: Decimal
    line_count: int


class TopProductRead(BaseModel):
    sku: str
    product_name: str
    category: str | None
    units_sold: Decimal
    revenue: Decimal
    line_count: int


class RecentTransactionRead(BaseModel):
    transaction_id: str
    transaction_date: datetime
    amount: Decimal
    line_items: int
    units_sold: Decimal


class SalesSummaryRead(BaseModel):
    business_id: UUID
    timezone: str
    start_date: date | None
    end_date: date | None
    total_revenue: Decimal
    transaction_count: int
    average_order_value: Decimal
    units_sold: Decimal
    daily_sales: list[DailySalesRead]
    top_products: list[TopProductRead]
    recent_transactions: list[RecentTransactionRead]
