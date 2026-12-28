"""Pictures that stores upload."""
from datetime import timedelta

import pytest
from sqlmodel import select

from config import settings
from models.image import Image
from models.merchant import Product
from services import images
from tests.integration.test_features import buyer, owner  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401
from utils.time import utc_now

pytestmark = pytest.mark.usefixtures("shop")
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
HONEY = {"product_id": "honey", "name": "Honey", "category": "grocery", "price_inr": 449}


def upload(client, headers, data=PNG, merchant="shop"):
    return client.post(f"/v1/merchants/{merchant}/images", content=data, headers={**headers, "Content-Type": "image/png"})


def path(url):
    return url[url.index("/v1/"):]


def use(client, headers, url):
    return client.put("/v1/merchants/shop/products/honey", headers=headers, json={**HONEY, "image_url": url})


@pytest.mark.parametrize("data, content_type", [
    (PNG, "image/png"), (b"\xff\xd8\xff\xe0 \\u0000", "image/jpeg"), (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
])
def test_upload_and_show(client, owner, data, content_type):  # noqa: F811
    url = upload(client, owner, data).json()["url"]
    shown = client.get(path(url))
    assert shown.content == data and shown.headers["content-type"] == content_type
    assert "immutable" in shown.headers["cache-control"] and "sandbox" in shown.headers["content-security-policy"]
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert client.get("/v1/merchants/shop").headers["cache-control"] == "no-store"
    assert use(client, owner, url).json()["image_url"] == url


@pytest.mark.parametrize("data", [b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>", b"<html>", b"GIF89a", b"RIFF1234WAVE"])
def test_other_files_are_refused(client, owner, session, data):  # noqa: F811
    assert upload(client, owner, data).status_code == 422
    assert not session.exec(select(Image)).all()


def test_an_empty_or_large_file_is_refused(client, owner):  # noqa: F811
    assert upload(client, owner, b"").status_code == 422
    assert upload(client, owner, PNG + bytes(1_048_576)).status_code == 413


def test_only_for_managers_of_the_store(client, owner, buyer):  # noqa: F811
    assert upload(client, {}).status_code in (401, 403)
    assert upload(client, buyer).status_code == 403
    other, _ = signup(client, "other@shop.com", "MERCHANT_OWNER")
    assert upload(client, other).status_code == 403
    assert upload(client, owner, merchant="nowhere").status_code == 404


def test_unknown_picture(client):
    assert client.get("/v1/images/nothing").status_code == 404


def test_unused_pictures_are_removed_after_a_day(client, owner, session):  # noqa: F811
    used, logo, replaced, new = [upload(client, owner).json()["url"] for _ in range(4)]
    use(client, owner, used)
    client.patch("/v1/merchants/shop", headers=owner, json={"logo_url": logo})
    for image in session.exec(select(Image)).all():
        if image.image_id not in new:
            image.created_at = utc_now() - timedelta(days=2)
            session.add(image)
    session.commit()
    assert upload(client, owner).status_code == 201
    assert [client.get(path(url)).status_code for url in (used, logo, replaced, new)] == [200, 200, 404, 200]


def test_a_store_has_a_limit(client, owner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(images, "MAX_IMAGES", 1)
    assert upload(client, owner).status_code == 201
    assert upload(client, owner).json()["error"]["code"] == "TOO_MANY_IMAGES"


def test_links_follow_the_api_to_another_address(client, session, monkeypatch, owner):  # noqa: F811
    from sqlalchemy import text as sql
    url = upload(client, owner).json()["url"]
    path = url.removeprefix(settings.base_url)
    client.patch("/v1/merchants/shop", json={"logo_url": url}, headers=owner)
    product = session.exec(select(Product).where(Product.merchant_id == "shop")).first()
    for stored in (url, "http://old.example.com" + path):  # the second as saved by an older version
        session.execute(sql("update products set image_url = :link where id = :id"), {"link": stored, "id": product.id})
        session.commit()
        monkeypatch.setattr(settings, "base_url", "https://new.example.com/")
        session.expire_all()
        assert product.image_url == "https://new.example.com" + path
    assert client.get("/v1/merchants/shop").json()["logo_url"] == "https://new.example.com" + path
    assert session.execute(sql("select logo_url from merchants where merchant_id = 'shop'")).scalar() == path
    product.image_url = "https://cdn.example.com/v1/images/photo.jpg"  # someone else's picture stays theirs
    session.commit()
    session.refresh(product)
    assert product.image_url == "https://cdn.example.com/v1/images/photo.jpg"
