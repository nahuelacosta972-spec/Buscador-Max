import json
import pytest
from django.test import Client as HttpClient
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from core.auth import issue_key
from core.models import Credential, Search, Product, Profile, Source, Audit, Candidate, Batch, Operator

pytestmark = pytest.mark.django_db
BASE = "/api/v1/"

def post(http, path, data):
    return http.post(BASE + path, data=json.dumps(data), content_type="application/json")

def test_authentication(http, token):
    assert http.get(BASE + "status").status_code == 200
    assert HttpClient().get(BASE + "status").status_code == 401
    assert HttpClient(HTTP_AUTHORIZATION="Bearer invalid").get(BASE + "status").status_code == 401
    assert post(HttpClient(HTTP_AUTHORIZATION="Bearer invalid"), "products/search", {"name": "producto"}).status_code == 401
    token[0].revoked_at = __import__('django.utils.timezone', fromlist=['now']).now()
    token[0].save()
    assert http.get(BASE + "status").status_code == 401

def test_tenant_identity_cannot_be_supplied(http, other):
    result = post(http, "products/search", {"name": "tornillo", "client_id": other.id})
    assert result.status_code == 422
    assert Search.objects.count() == 0

def test_tenant_and_profile_isolation(http, other):
    record = Search.objects.create(client=other, profile=Profile.objects.first(), kind="products", query={}, fingerprint="x")
    assert http.get(BASE + "searches/" + record.id).status_code == 404
    candidate = Candidate.objects.create(search=record, title="Privado")
    assert http.get(BASE + "candidates/" + candidate.id).status_code == 404
    assert post(http, "images/import", {"candidate_id": candidate.id, "rights": "Permiso ficticio documentado"}).status_code == 404
    assert post(http, "products/search", {"name": "producto", "profile": "inexistente"}).status_code == 403

def test_admin_permissions(http, admin):
    assert http.get(BASE + "admin/summary").status_code == 403
    assert admin.get(BASE + "admin/summary").status_code == 200
    assert http.get(BASE + "admin/credentials").status_code == 403
    assert HttpClient().get("/openapi.json").status_code == 302
    assert admin.get("/openapi.json").status_code == 200

def test_cookie_auth_requires_csrf(admin):
    user = get_user_model().objects.get(username="operador")
    strict = HttpClient(enforce_csrf_checks=True)
    strict.force_login(user)
    result = post(strict, "admin/profiles", {"slug": "x", "name": "X", "rules": {}})
    assert result.status_code == 403

def test_key_generation_rotation_and_revocation(admin, tenant):
    r = post(admin, "admin/credentials", {"client_id": tenant.id, "label": "ERP ficticio", "permissions": ["search"]})
    # Operator clients cannot receive integration keys.
    assert r.status_code == 404
    from core.models import Client
    customer = Client.objects.create(name="Sistema ficticio", permissions=["search"])
    customer.profiles.set(Profile.objects.all())
    data = post(admin, "admin/credentials", {"client_id": customer.id, "label": "ERP ficticio", "permissions": ["search"]}).json()["data"]
    raw = data["key_once"]
    assert raw not in str(list(Credential.objects.values()))
    assert "key_once" not in str(admin.get(BASE + "admin/credentials").json())
    before = HttpClient(HTTP_AUTHORIZATION="Bearer " + raw)
    assert before.get(BASE + "status").status_code == 200
    new = post(admin, "admin/credentials/" + data["id"] + "/rotate", {}).json()["data"]
    assert before.get(BASE + "status").status_code == 401
    after = HttpClient(HTTP_AUTHORIZATION="Bearer " + new["key_once"])
    assert after.get(BASE + "status").status_code == 200
    assert post(admin, "admin/credentials/" + new["id"] + "/revoke", {}).status_code == 200
    assert after.get(BASE + "status").status_code == 401

def test_revoked_scope_and_suspension(http, tenant):
    tenant.permissions = ["library"]
    tenant.save()
    assert post(http, "products/search", {"name": "producto"}).status_code == 403
    tenant.active = False
    tenant.save()
    assert http.get(BASE + "library").status_code == 401

def test_local_search_cache_and_history(http, tenant, other):
    Product.objects.create(client=tenant, name="Champú 1000 ml", normalized="champu 1000 ml", attributes={"volume": "1 l"})
    Product.objects.create(client=other, name="Champú secreto", normalized="champu secreto")
    query = {"name": "champú", "profile": "belleza", "attributes": {"volume": "1000 cc"}}
    first = post(http, "products/search", query)
    assert first.status_code == 200, first.content
    first = first.json()["data"]
    assert len(first["candidates"]) == 1
    assert first["candidates"][0]["classification"] == "preferred"
    assert first["candidates"][0]["verified"] is False
    second = post(http, "products/search", query).json()["data"]
    assert second["cache_hit"] is True
    assert first["id"] != second["id"]
    assert Search.objects.count() == 2
    assert Audit.objects.filter(action="search.products").count() == 2

def test_rate_limits(http, tenant):
    tenant.per_minute = 1
    tenant.save()
    assert post(http, "products/search", {"name": "tornillo"}).status_code == 200
    r = post(http, "products/search", {"name": "tornillo"})
    assert r.status_code == 429
    assert r["Retry-After"] == "60"

def test_daily_limits(http, tenant):
    tenant.per_day = 0
    tenant.save()
    assert post(http, "products/search", {"name": "tornillo"}).status_code == 429

def test_source_outage_continues_local(http, tenant, monkeypatch):
    source = Source.objects.create(name="Motor de prueba", kind="searxng", base_url="https://search.example.invalid", enabled=True, terms_accepted=True)
    tenant.sources.add(source)
    Product.objects.create(client=tenant, name="Tornillo local", normalized="tornillo local")
    from core.errors import ServiceError
    def fail(*args):
        raise ServiceError("source_unavailable", "private debug must never leak")
    monkeypatch.setattr("core.search.metasearch", fail)
    r = post(http, "products/search", {"name": "tornillo"})
    assert r.status_code == 200
    assert r.json()["data"]["degraded"] is True
    assert len(r.json()["data"]["candidates"]) == 1
    assert b"private debug" not in r.content

def test_duplicate_urls_and_external_results(http, tenant, monkeypatch):
    source = Source.objects.create(name="Motor sintético", kind="searxng", base_url="https://search.example.invalid", enabled=True, terms_accepted=True)
    tenant.sources.add(source)
    row = {"title": "Tornillo", "url": "https://catalog.example.invalid/product", "image_url": "https://catalog.example.invalid/photo.jpg", "source": source}
    monkeypatch.setattr("core.search.metasearch", lambda *args: ([row, row], False))
    r = post(http, "images/search", {"name": "tornillo"})
    assert len(r.json()["data"]["candidates"]) == 1

def test_unknown_attribute(http):
    assert post(http, "products/search", {"name": "producto", "attributes": {"execute": "x"}}).status_code == 400

def test_invalid_typed_measurement(http):
    assert post(http, "products/search", {"name": "champú", "profile": "belleza", "attributes": {"volume": "mucho"}}).status_code == 400

def test_cache_invalidated_after_index_update(http, tenant):
    product = Product.objects.create(client=tenant, name="Tornillo inicial", normalized="tornillo inicial")
    assert post(http, "products/search", {"name": "tornillo"}).status_code == 200
    product.name = "Tornillo corregido"
    product.save()
    result = post(http, "products/search", {"name": "tornillo"}).json()["data"]
    assert result["cache_hit"] is False
    assert result["candidates"][0]["title"] == "Tornillo corregido"

def test_failed_search_never_becomes_cache(http, monkeypatch):
    from core import search
    original = search.local_results
    def fail(*args):
        raise RuntimeError("Synthetic interrupted lookup")
    monkeypatch.setattr(search, "local_results", fail)
    assert post(http, "products/search", {"name": "tornillo"}).status_code == 500
    assert Search.objects.get().state == "failed"
    monkeypatch.setattr(search, "local_results", original)
    result = post(http, "products/search", {"name": "tornillo"}).json()["data"]
    assert result["cache_hit"] is False
    assert result["state"] == "completed"

def test_admin_creates_clients_profiles_and_sources(admin):
    rule = {"attributes": {"tone": {"type": "text", "required": True, "equivalences": {"rojo": "red"}}}}
    assert post(admin, "admin/profiles", {"slug": "especial", "name": "Especial", "rules": rule}).status_code == 200
    source = post(admin, "admin/sources", {"name": "Catálogo", "kind": "catalog", "base_url": "https://catalog.example.invalid", "enabled": True, "terms_accepted": True, "usage_notes": "Autorización sintética"}).json()["data"]
    result = post(admin, "admin/clients", {"name": "Comercio ficticio", "profiles": ["especial"], "sources": [source["id"]], "permissions": ["search"]})
    assert result.status_code == 200
    data = result.json()["data"]
    assert data["profiles"] == ["especial"]
    assert data["sources"] == [source["id"]]
    assert post(admin, "admin/sources", {"name": "Insegura", "kind": "catalog", "base_url": "file:///etc/passwd"}).status_code == 400

def test_batch_processing_and_polling(http, tenant, other):
    result = post(http, "batches", {"searches": [{"name": "tornillo"}, {"name": "arandela"}]})
    assert result.status_code == 200
    job_id = result.json()["data"]["id"]
    call_command("runjobs", max_jobs=1)
    job = http.get(BASE + "batches/" + job_id).json()["data"]
    assert job["state"] == "completed" and len(job["results"]) == 2
    key, raw = issue_key(other, "Otro", ["batch"])
    assert HttpClient(HTTP_AUTHORIZATION="Bearer " + raw).get(BASE + "batches/" + job_id).status_code == 404

def test_queued_key_revocation(http, token):
    job = post(http, "batches", {"searches": [{"name": "tornillo"}]}).json()["data"]
    from django.utils import timezone
    token[0].revoked_at = timezone.now()
    token[0].save()
    call_command("runjobs", max_jobs=1)
    assert Batch.objects.get(pk=job["id"]).state == "failed"
    assert Search.objects.count() == 0

def test_bootstrap_is_idempotent(tenant):
    profile = Profile.objects.get(slug="universal")
    profile.name = "Personalizado"
    profile.save()
    call_command("bootstrap", profiles_only=True)
    assert Profile.objects.get(slug="universal").name == "Personalizado"

def test_database_foreign_key_integrity(tenant):
    with pytest.raises(IntegrityError), transaction.atomic():
        # Deferred constraint is checked at commit on PostgreSQL/SQLite.
        Credential.objects.create(client_id="missing", label="Invalid", prefix="x", verifier="x")
        from django.db import connection
        connection.check_constraints()

def test_login_throttles_and_security_headers(tenant):
    c = HttpClient()
    for _ in range(10):
        c.post("/login/", {"username": "nobody", "password": "invalid"})
    response = c.post("/login/", {"username": "nobody", "password": "invalid"})
    assert response.status_code == 429
    assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
    assert response["Cache-Control"] == "no-store"
