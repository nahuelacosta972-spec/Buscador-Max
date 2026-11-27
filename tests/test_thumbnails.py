import base64
import io
import pytest
from PIL import Image
from django.core.cache import cache
from core.models import Candidate, Search, Source, Profile
from core.search import thumbnail_ref

pytestmark = pytest.mark.django_db


@pytest.fixture
def thumb_candidate(tenant):
    cache.clear()
    source = Source.objects.create(name="Motor sintético", kind="searxng",
        base_url="https://search.example.invalid", enabled=True, terms_accepted=True)
    tenant.sources.add(source)
    search = Search.objects.create(client=tenant, profile=Profile.objects.first(),
        kind="images", state="completed", query={}, fingerprint="thumbs")
    return Candidate.objects.create(search=search, source=source, title="Producto",
        image_url="https://original.example.invalid/full.png",
        thumbnail_ref="https://thumb.example.invalid/small.png")


def post(http, ids):
    return http.post("/api/v1/thumbnails", data={"candidate_ids": ids}, content_type="application/json")


def png(w=180, h=120):
    f = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(f, "PNG")
    return f.getvalue()


def test_thumbnail_reference_only_explicit():
    original = "https://example.invalid/full.png"
    assert thumbnail_ref({"img_src": original}, original) == ""
    assert thumbnail_ref({"thumbnail_src": original}, original) == ""
    assert thumbnail_ref({"thumbnail_src": "http://example.invalid/small.png"}, original) == ""
    assert thumbnail_ref({"thumbnail_src": "https://example.invalid/small.png"}, original) != ""
    assert thumbnail_ref({"thumbnail_src": "data:image/png;base64," + base64.b64encode(png()).decode()}, original).startswith("data:")


def test_batch_fetches_only_thumbnail(http, thumb_candidate, monkeypatch):
    calls = []
    def download(url, **kw):
        calls.append(url)
        assert kw["redirects"] == 0
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n", "text/plain", url
        assert url == thumb_candidate.thumbnail_ref
        assert kw["max_bytes"] == 256 * 1024
        return png(), "image/png", url
    monkeypatch.setattr("core.thumbnails.download", download)
    r = post(http, [thumb_candidate.id])
    assert r.status_code == 200, r.content
    data = r.json()["data"][0]
    assert data["state"] == "ready"
    assert "width" not in data and "original_sha256" not in data
    assert thumb_candidate.image_url not in calls
    with Image.open(io.BytesIO(base64.b64decode(data["thumbnail_base64"]))) as im:
        assert im.format == "WEBP" and max(im.size) <= 240


def test_missing_thumbnail_never_downloads_original(http, thumb_candidate, monkeypatch):
    thumb_candidate.thumbnail_ref = ""
    thumb_candidate.save()
    monkeypatch.setattr("core.thumbnails.download", lambda *a, **kw: pytest.fail("network"))
    assert post(http, [thumb_candidate.id]).json()["data"][0]["state"] == "missing"


def test_inline_thumbnail_no_network(http, thumb_candidate, monkeypatch):
    thumb_candidate.thumbnail_ref = "data:image/png;base64," + base64.b64encode(png()).decode()
    thumb_candidate.save()
    monkeypatch.setattr("core.thumbnails.download", lambda *a, **kw: pytest.fail("network"))
    assert post(http, [thumb_candidate.id]).json()["data"][0]["state"] == "ready"


def test_batch_tenant_isolation(http, thumb_candidate, other, monkeypatch):
    thumb_candidate.search.client = other
    thumb_candidate.search.save()
    monkeypatch.setattr("core.thumbnails.download", lambda *a, **kw: pytest.fail("network"))
    assert post(http, [thumb_candidate.id]).status_code == 404


def test_batch_size_limit(http, thumb_candidate):
    assert post(http, [thumb_candidate.id] * 11).status_code == 422


def test_thumbnail_robots_denied(http, thumb_candidate, monkeypatch):
    def download(url, **kw):
        assert url.endswith("/robots.txt")
        return b"User-agent: *\nDisallow: /\n", "text/plain", url
    monkeypatch.setattr("core.thumbnails.download", download)
    assert post(http, [thumb_candidate.id]).json()["data"][0]["state"] == "unavailable"


def test_thumbnail_oversize_rejected(http, thumb_candidate, monkeypatch):
    def download(url, **kw):
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n", "text/plain", url
        return png(1400, 1400), "image/png", url
    monkeypatch.setattr("core.thumbnails.download", download)
    assert post(http, [thumb_candidate.id]).json()["data"][0]["state"] == "unavailable"
