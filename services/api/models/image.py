"""Pictures that stores upload. Kept in the database, so no file storage has to be set up."""
import uuid

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from utils.time import utc_now


class Image(SQLModel, table=True):
    __tablename__ = "images"

    id: int | None = Field(default=None, primary_key=True)
    image_id: str = Field(default_factory=lambda: uuid.uuid4().hex, unique=True, index=True)
    merchant_id: str = Field(foreign_key="merchants.merchant_id", index=True)
    content_type: str
    data: bytes
    created_at: NaiveDatetime = Field(default_factory=utc_now)
