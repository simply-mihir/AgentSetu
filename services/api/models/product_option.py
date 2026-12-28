"""
Sizes, colours and other choices. Each choice is a product of its own, with its own
price and stock; this table says which ones belong together and how they differ.
"""
import json

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class ProductOption(SQLModel, table=True):
    __tablename__ = "product_options"
    __table_args__ = (UniqueConstraint("merchant_id", "product_id", name="uq_product_option"),)

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    product_id: str
    group_id: str = Field(index=True)
    options_json: str  # {"Size": "M", "Colour": "Red"}

    @property
    def options(self) -> dict[str, str]:
        return json.loads(self.options_json)
