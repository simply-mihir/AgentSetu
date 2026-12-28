"""When a store wants an email about low stock."""
from sqlmodel import Field, SQLModel

DEFAULT_LOW_STOCK = 5


class StockAlert(SQLModel, table=True):
    """Stores without a row get the default."""
    __tablename__ = "stock_alerts"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True, index=True)
    # This many or fewer are left; none = no emails. No default here: it would be saved in place of none.
    low_stock_at: int | None
