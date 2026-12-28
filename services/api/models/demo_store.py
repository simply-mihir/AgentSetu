"""Stores with invented sales that visitors of a demo try out. Each belongs to one visitor."""
from sqlmodel import Field, SQLModel


class DemoStore(SQLModel, table=True):
    """Only its owner finds these products, so visitors do not see each other's stores."""
    __tablename__ = "demo_stores"

    id: int | None = Field(default=None, primary_key=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", unique=True)
    owner_id: str = Field(foreign_key="users.user_id", index=True)
