"""Uploaded pictures of products and stores."""
from datetime import timedelta

from sqlalchemy import delete
from sqlmodel import Session, col, func, select

from config import settings
from database import run_update
from errors import APIError, ErrorCode
from models.image import Image
from models.merchant import Merchant, Product
from utils.pictures import PATH
from utils.time import utc_now

MAX_IMAGES = 2000  # per store
UNUSED_AFTER = timedelta(days=1)  # until then, the form it was uploaded in may still be open


def _content_type(data: bytes) -> str:
    """From the file itself. SVG is refused, because it can contain scripts."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise APIError(ErrorCode.VALIDATION, "Please choose a JPEG, PNG or WebP picture.", 422)


def save(session: Session, merchant: Merchant, data: bytes) -> str:
    """Store a picture and return its address."""
    content_type = _content_type(data)
    _delete_unused(session, merchant)
    count = session.exec(select(func.count()).select_from(Image).where(Image.merchant_id == merchant.merchant_id)).one()
    if count >= MAX_IMAGES:
        raise APIError("TOO_MANY_IMAGES", f"A store can have {MAX_IMAGES} pictures. Remove some first.", 409)
    image = Image(merchant_id=merchant.merchant_id, content_type=content_type, data=data)
    session.add(image)
    session.commit()
    return f"{settings.base_url.rstrip('/')}{PATH}{image.image_id}"


def _delete_unused(session: Session, merchant: Merchant) -> None:
    """Pictures that were replaced, or uploaded without saving the product."""
    old = set(session.exec(select(Image.image_id).where(
        Image.merchant_id == merchant.merchant_id, Image.created_at < utc_now() - UNUSED_AFTER)).all())
    if not old:
        return
    links = session.exec(select(Product.image_url).where(
        Product.merchant_id == merchant.merchant_id, col(Product.image_url).contains(PATH))).all()
    used = {link.rsplit("/", 1)[-1] for link in (*links, merchant.logo_url)}
    if unused := old - used:
        run_update(session, delete(Image).where(col(Image.image_id).in_(unused)))


def find(session: Session, image_id: str) -> Image:
    image = session.exec(select(Image).where(Image.image_id == image_id)).first()
    if not image:
        raise APIError(ErrorCode.NOT_FOUND, "Picture not found.", 404)
    return image
