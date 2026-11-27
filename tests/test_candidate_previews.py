import base64
import io
import pytest
from PIL import Image
from django.test import Client as HttpClient
from core.models import Source, Search, Candidate, Profile, Asset
from core.errors import ServiceError
from core.previews import preview_bytes
from core.rules import classify

pytestmark = pytest.mark.django_db


@pytest.fixture
def candidate(tenant):
    source = Source.objects.create(name="Motor ficticio", kind="searxng",
        base_url="https://search.example.invalid", enabled=True, terms_accepted=True)
    tenant.sources.add(source)
    search = Search.objects.create(client=tenant, profile=Profile.objects.first(),
        kind="images", state="completed", query={}, fingerprint="preview")
    return Candidate.objects.create(search=search, source=source, title="Producto",
        image_url="https://catalog.example.invalid/photo.png")


def path(candidate):
    return "/api/v1/candidates/" + candidate.id + "/preview"


def photo(width=1200, height=600):
    f = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(f, "PNG")
    return f.getvalue()


def mock_source(monkeypatch):
    monkeypatch.setattr("core.previews.robots_allowed", lambda url: 0)
    monkeypatch.setattr("core.previews.download", lambda url, **kw: (photo(), "image/png", url))


def test_preview_dimensions_and_no_import(http, candidate, monkeypatch):
    mock_source(monkeypatch)
    response = http.post(path(candidate), data={}, content_type="application/json")
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert (data["width"], data["height"]) == (1200, 600)
    with Image.open(io.BytesIO(base64.b64decode(data["thumbnail_base64"]))) as im:
        assert im.format == "WEBP"
        assert max(im.size) == 384
    assert Asset.objects.count() == 0


def test_preview_auth_and_isolation(http, candidate, other, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("must not fetch an unauthorized candidate")
    monkeypatch.setattr("core.previews.download", no_network)
    assert HttpClient().post(path(candidate), data={}, content_type="application/json").status_code == 401
    candidate.search.client = other
    candidate.search.save()
    assert http.post(path(candidate), data={}, content_type="application/json").status_code == 404


def test_preview_source_disabled(http, candidate, monkeypatch):
    candidate.source.enabled = False
    candidate.source.save()
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("disabled source"))
    assert http.post(path(candidate), data={}, content_type="application/json").status_code == 403


def test_preview_robots_failure(http, candidate, monkeypatch):
    def denied(url):
        raise ServiceError("robots_denied", "Denied")
    monkeypatch.setattr("core.previews.robots_allowed", denied)
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("robots denied"))
    assert http.post(path(candidate), data={}, content_type="application/json").status_code == 400


def test_preview_validation(settings):
    settings.BM_MAX_PIXELS = 100000
    with pytest.raises(ServiceError):
        preview_bytes(photo())
    with pytest.raises(ServiceError):
        preview_bytes(b"not an image")


def test_preview_no_upscale():
    data = preview_bytes(photo(120, 60))
    assert (data["width"], data["height"]) == (120, 60)
    with Image.open(io.BytesIO(base64.b64decode(data["thumbnail_base64"]))) as im:
        assert im.size == (120, 60)


@pytest.mark.parametrize("title,expected", [
    ("Producto 1 Lt", "preferred"),
    ("Producto 1000 ml", "preferred"),
    ("Producto x1L", "preferred"),
    ("Producto 1 L - 900 cc", "excluded"),
    ("Producto 900 cc", "excluded"),
    ("Producto", "review"),
])
def test_free_text_volume(title, expected):
    assert classify({"name": "Producto 1 litro"}, {"title": title}, {})["classification"] == expected


def original_path(candidate):
    return "/api/v1/candidates/" + candidate.id + "/original"


def original_payload(**kw):
    import hashlib
    return {"expected_sha256": hashlib.sha256(photo()).hexdigest(),
            "rights": "Permiso documentado del catálogo de prueba",
            "visual_confirmed": True, "rights_confirmed": True, **kw}


def authorized_catalog(tenant):
    source = Source.objects.create(name="Catálogo ficticio autorizado", kind="catalog",
        base_url="https://catalog.example.invalid/", enabled=True, terms_accepted=True,
        import_allowed=True)
    tenant.sources.add(source)
    return source


def test_delivery_exact_bytes_and_audit(http, tenant, candidate, monkeypatch):
    from core.models import Audit
    authorized_catalog(tenant)
    mock_source(monkeypatch)
    response = http.post(original_path(candidate), data=original_payload(), content_type="application/json")
    assert response.status_code == 200, response.content
    assert response.content == photo()
    assert response["Content-Type"] == "image/png"
    assert Audit.objects.filter(client=tenant, action="image.deliver", object_id=candidate.id).exists()
    assert Asset.objects.count() == 0


def test_delivery_without_catalog_denied(http, candidate, monkeypatch):
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("not authorized"))
    assert http.post(original_path(candidate), data=original_payload(), content_type="application/json").status_code == 403


def test_delivery_requires_confirmation(http, tenant, candidate, monkeypatch):
    authorized_catalog(tenant)
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("not confirmed"))
    assert http.post(original_path(candidate), data=original_payload(rights_confirmed=False), content_type="application/json").status_code == 403


def test_delivery_changed_bytes_rejected(http, tenant, candidate, monkeypatch):
    authorized_catalog(tenant)
    mock_source(monkeypatch)
    assert http.post(original_path(candidate), data=original_payload(expected_sha256="a"*64), content_type="application/json").status_code == 409


def test_delivery_search_token_cannot_download(tenant, candidate, monkeypatch):
    from core.auth import issue_key
    authorized_catalog(tenant)
    _, raw = issue_key(tenant, "Search only", ["search"])
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("no delivery scope"))
    client = HttpClient(HTTP_AUTHORIZATION="Bearer " + raw)
    assert client.post(original_path(candidate), data=original_payload(), content_type="application/json").status_code == 403


def test_delivery_other_tenant_rejected(http, candidate, other, monkeypatch):
    candidate.search.client = other
    candidate.search.save()
    monkeypatch.setattr("core.previews.download", lambda *a, **kw: pytest.fail("foreign candidate"))
    assert http.post(original_path(candidate), data=original_payload(), content_type="application/json").status_code == 404
