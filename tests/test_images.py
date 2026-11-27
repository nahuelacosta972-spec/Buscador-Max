import io
import json
import pytest
from PIL import Image
from django.test import Client as HttpClient
from core.models import Source, Search, Candidate, Profile, Asset
from core.auth import issue_key
from core.images import normalize_image
from core.errors import ServiceError

pytestmark = pytest.mark.django_db

def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (80, 90), "blue").save(stream, "PNG")
    return stream.getvalue()

@pytest.fixture
def candidate(tenant):
    source = Source.objects.create(name="Catálogo sintético", kind="catalog", base_url="https://catalog.example.invalid",
        enabled=True, terms_accepted=True, import_allowed=True, interval_seconds=1)
    tenant.sources.add(source)
    record = Search.objects.create(client=tenant, profile=Profile.objects.first(), kind="images", query={}, fingerprint="x")
    return Candidate.objects.create(search=record, title="Producto de prueba", source=source,
        image_url="https://catalog.example.invalid/test.png", url="https://catalog.example.invalid/item")

def import_request(http, candidate):
    return http.post("/api/v1/images/import", data=json.dumps({"candidate_id": candidate.id,
        "rights": "Permiso sintético para pruebas"}), content_type="application/json")

@pytest.fixture
def network(monkeypatch):
    monkeypatch.setattr("core.images.robots_allowed", lambda url: 0)
    monkeypatch.setattr("core.images.download", lambda *args, **kwargs: (image_bytes(), "image/png", args[0]))
    monkeypatch.setattr("core.images.reserve_source", lambda source: None)

@pytest.mark.django_db(transaction=True)
def test_import_pending_duplicate_thumbnail_and_review(http, candidate, library, network):
    first = import_request(http, candidate)
    assert first.status_code == 200, first.content
    asset = first.json()["data"]
    assert asset["state"] == "pending"
    second = import_request(http, candidate).json()
    assert second["meta"]["duplicate"] is True
    assert second["data"]["id"] == asset["id"]
    assert Asset.objects.count() == 1
    thumb = http.get(asset["preview_url"])
    assert thumb.status_code == 200 and thumb["Content-Type"] == "image/webp"
    thumb.close()
    url = "/api/v1/library/" + asset["id"] + "/review"
    assert http.post(url, data=json.dumps({"state": "approved"}), content_type="application/json").status_code == 400
    result = http.post(url, data=json.dumps({"state": "approved", "visual_confirmed": True, "rights_confirmed": True}), content_type="application/json")
    assert result.status_code == 200 and result.json()["data"]["state"] == "approved"

def test_asset_isolation_and_sharing(http, candidate, library, network, other, admin):
    asset = import_request(http, candidate).json()["data"]
    _, raw = issue_key(other, "Otro", ["library", "approve"])
    stranger = HttpClient(HTTP_AUTHORIZATION="Bearer " + raw)
    assert stranger.get("/api/v1/library").json()["data"] == []
    assert stranger.get(asset["preview_url"]).status_code == 404
    result = admin.post("/api/v1/admin/library/" + asset["id"] + "/share", data=json.dumps({"clients": [other.id]}), content_type="application/json")
    assert result.status_code == 200
    assert len(stranger.get("/api/v1/library").json()["data"]) == 1
    result = stranger.post("/api/v1/library/" + asset["id"] + "/review", data=json.dumps({"state": "rejected"}), content_type="application/json")
    assert result.status_code == 404

def test_unmounted_library_writes_nothing(http, candidate, library, network, settings):
    settings.BM_REQUIRE_MOUNT = True
    result = import_request(http, candidate)
    assert result.status_code == 503
    assert list(library.iterdir()) == []

def test_missing_library_not_created(http, candidate, library, network, settings):
    settings.BM_LIBRARY_ROOT = library / "missing"
    assert import_request(http, candidate).status_code == 503
    assert not settings.BM_LIBRARY_ROOT.exists()

@pytest.mark.parametrize("limit", ["tenant", "global", "reserve"])
def test_storage_guards(http, candidate, library, network, tenant, settings, limit):
    if limit == "tenant":
        tenant.storage_limit = 1
        tenant.save()
    elif limit == "global":
        settings.BM_LIBRARY_LIMIT = 1
    else:
        settings.BM_DISK_RESERVE = 10**18
    assert import_request(http, candidate).status_code == 409
    assert Asset.objects.count() == 0

def test_no_permission_to_import_from_source(http, candidate, library, network):
    source = candidate.source
    source.import_allowed = False
    source.save()
    assert import_request(http, candidate).status_code == 403

def test_invalid_bytes_and_svg(http, candidate, library, network, monkeypatch):
    monkeypatch.setattr("core.images.download", lambda *args, **kwargs: (b"<svg><script/></svg>", "image/png", args[0]))
    assert import_request(http, candidate).status_code == 400
    assert Asset.objects.count() == 0

def test_dimensions_and_non_image_formats(settings):
    settings.BM_MAX_PIXELS = 50
    with pytest.raises(ServiceError):
        normalize_image(image_bytes())
    with pytest.raises(ServiceError):
        normalize_image(b"not an image")

def test_lock_contention(http, candidate, library, network):
    import fcntl
    with (library / ".write.lock").open("w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        assert import_request(http, candidate).status_code == 429


def test_failed_import_does_not_poison_other_decoders():
    from django.test import override_settings
    from core.previews import preview_bytes
    from core.thumbnails import _thumbnail

    data = image_bytes()
    original_limit = Image.MAX_IMAGE_PIXELS

    with override_settings(BM_MAX_PIXELS=50):
        with pytest.raises(ServiceError):
            normalize_image(data)

    assert Image.MAX_IMAGE_PIXELS == original_limit
    assert preview_bytes(data)["width"] == 80
    assert _thumbnail(data)

    normalize_image(data)
    assert Image.MAX_IMAGE_PIXELS == original_limit
