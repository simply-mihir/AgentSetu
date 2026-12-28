"""Upload pictures, and show them to everyone."""
from fastapi import APIRouter, Body, Depends, Request, Response
from sqlmodel import Session

from auth.dependencies import get_current_user
from database import get_session
from models.user import User
from routes.merchants import _get_managed_merchant
from services import images
from utils.rate_limit import limiter

store_router = APIRouter()
router = APIRouter()


@store_router.post("/{merchant_id}/images", status_code=201, summary="Upload a JPEG, PNG or WebP picture of up to 1 MB")
@limiter.limit("60/minute")
def upload(
    request: Request, merchant_id: str, body: bytes = Body(media_type="application/octet-stream"),
    session: Session = Depends(get_session), user: User = Depends(get_current_user),
):
    """The body is the file itself. Use the returned `url` as `image_url` of a product or `logo_url` of a store."""
    return {"url": images.save(session, _get_managed_merchant(session, merchant_id, user), body)}


@router.get("/{image_id}", summary="Show an uploaded picture", response_class=Response)
def show(image_id: str, session: Session = Depends(get_session)):
    image = images.find(session, image_id)
    return Response(image.data, media_type=image.content_type, headers={
        "Cache-Control": "public, max-age=31536000, immutable",  # another picture gets another address
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cross-Origin-Resource-Policy": "cross-origin",
    })
