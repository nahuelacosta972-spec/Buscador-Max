import shutil
from contextlib import suppress
from urllib.parse import urlsplit
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction, IntegrityError, connection
from django.db.models import Sum, Avg, Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import NinjaAPI
from ninja.errors import ValidationError, AuthenticationError, AuthorizationError, HttpError
from .auth import TokenAuth, PanelAuth, require, issue_key, audit
from .models import Client, Credential, Profile, Source, Search, Candidate, Asset, Audit, Batch, Product
from .schemas import SearchIn, ClientIn, KeyIn, ProfileIn, SourceIn, ImportIn, ApprovalIn, BatchIn, ShareIn, ProductIn, OriginalIn, ThumbnailBatchIn
from .errors import ServiceError
from .rules import validate_rules, normalize
from .search import perform_search, search_data, candidate_data, check_source, web_url
from .images import import_image, accessible_assets, asset_data, asset_path, library_ready
from .previews import candidate_preview, candidate_original
from .thumbnails import thumbnails

api = NinjaAPI(title="Buscador Max", version="1.0.0", docs_url=None, openapi_url=None,
               auth=[TokenAuth(), PanelAuth()])

def ok(data, **meta):
    return {"data": data, "meta": meta}

@api.exception_handler(ServiceError)
def service_error(request, exc):
    response = api.create_response(request, {"error": {"code": exc.code, "message": exc.message}}, status=exc.status)
    if exc.status == 429:
        response["Retry-After"] = "60"
    return response

@api.exception_handler(ValidationError)
def validation_error(request, exc):
    return api.create_response(request, {"error": {"code": "validation_error", "message": "Revise los parámetros enviados"}}, status=422)

@api.exception_handler(Http404)
@api.exception_handler(ObjectDoesNotExist)
def not_found(request, exc):
    return api.create_response(request, {"error": {"code": "not_found", "message": "Recurso inexistente"}}, status=404)

@api.exception_handler(AuthenticationError)
@api.exception_handler(AuthorizationError)
def unauthorized(request, exc):
    return api.create_response(request, {"error": {"code": "unauthorized", "message": "Autenticación requerida"}}, status=401)

@api.exception_handler(IntegrityError)
def integrity_error(request, exc):
    return api.create_response(request, {"error": {"code": "conflict", "message": "El registro ya existe o tiene referencias incompatibles"}}, status=409)

@api.exception_handler(HttpError)
def http_error(request, exc):
    return api.create_response(request, {"error": {"code": "forbidden" if exc.status_code == 403 else "request_error",
        "message": "Solicitud no autorizada" if exc.status_code == 403 else "Solicitud inválida"}}, status=exc.status_code)

@api.exception_handler(Exception)
def unexpected_error(request, exc):
    # No request bodies, credentials, database configuration or remote errors in responses.
    if getattr(request, "auth", None):
        with suppress(Exception):
            audit(request.auth, "error.internal")
    return api.create_response(request, {"error": {"code": "internal_error", "message": "No se pudo completar la operación"}}, status=500)

@api.get("/status", tags=["Servicio"])
def status(request):
    principal = require(request)
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return ok({"state": "operational", "version": "0.2.0", "client_id": principal.client.id, "capabilities": ["thumbnail_batch", "authorized_original"]})

@api.get("/profiles", tags=["Perfiles"])
def profiles(request):
    p = require(request, "search")
    return ok(list(p.client.profiles.values("slug", "name", "description", "rules")))

@api.post("/products/search", tags=["Búsquedas"])
def products_search(request, payload: SearchIn):
    return ok(perform_search(require(request, "search"), payload.model_dump(), "products"))

@api.post("/images/search", tags=["Búsquedas"])
def images_search(request, payload: SearchIn):
    return ok(perform_search(require(request, "search"), payload.model_dump(), "images"))

@api.get("/searches/{search_id}", tags=["Búsquedas"])
def search_detail(request, search_id: str):
    p = require(request, "search")
    return ok(search_data(get_object_or_404(Search, pk=search_id, client=p.client)))

@api.get("/candidates/{candidate_id}", tags=["Búsquedas"])
def candidate_detail(request, candidate_id: str):
    p = require(request, "search")
    return ok(candidate_data(get_object_or_404(Candidate, pk=candidate_id, search__client=p.client)))

@api.post("/thumbnails", tags=["Búsquedas"])
def preview_thumbnails(request, payload: ThumbnailBatchIn):
    return ok(thumbnails(require(request, "search"), payload.candidate_ids))


@api.post("/candidates/{candidate_id}/preview", tags=["Búsquedas"])
def preview_candidate(request, candidate_id: str):
    p = require(request, "search")
    candidate = get_object_or_404(Candidate.objects.select_related("search", "source"),
                                  pk=candidate_id, search__client=p.client)
    return ok(candidate_preview(p, candidate))

@api.post("/candidates/{candidate_id}/original", tags=["Búsquedas"])
def deliver_candidate(request, candidate_id: str, payload: OriginalIn):
    p = require(request, "deliver")
    if "search" not in p.permissions:
        raise ServiceError("forbidden", "La entrega requiere permiso de búsqueda", 403)
    candidate = get_object_or_404(Candidate.objects.select_related("search", "source"),
                                  pk=candidate_id, search__client=p.client)
    data, mime, source_id = candidate_original(p, candidate, payload)
    response = HttpResponse(data, content_type=mime)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["X-BM-Source-Id"] = str(source_id)
    response["X-BM-Original-SHA256"] = payload.expected_sha256
    return response


@api.get("/library", tags=["Biblioteca"])
def library(request, q: str = "", state: str = "", page: int = 1):
    p = require(request, "library")
    if page < 1 or page > 10000 or len(q) > 200:
        raise ServiceError("invalid_page", "Consulta de biblioteca inválida")
    rows = accessible_assets(p).filter(title__icontains=q)
    if state:
        rows = rows.filter(state=state)
    return ok([asset_data(a) for a in rows.order_by("-created_at")[(page-1)*24:page*24]], total=rows.count(), page=page)

@api.get("/library/{asset_id}/thumbnail", tags=["Biblioteca"])
def thumbnail(request, asset_id: str):
    return asset_file(request, asset_id, True)

@api.get("/library/{asset_id}/file", tags=["Biblioteca"])
def asset_original(request, asset_id: str):
    return asset_file(request, asset_id, False)

def asset_file(request, asset_id, thumb):
    p = require(request, "library")
    asset = get_object_or_404(accessible_assets(p), pk=asset_id)
    path = asset_path(asset, thumb)
    if not path.is_file() or path.is_symlink():
        raise ServiceError("asset_missing", "Archivo no disponible", 404)
    return FileResponse(path.open("rb"), content_type="image/webp")

@api.post("/images/import", tags=["Biblioteca"])
def images_import(request, payload: ImportIn):
    p = require(request, "import")
    candidate = get_object_or_404(Candidate.objects.select_related("search"), pk=payload.candidate_id, search__client=p.client)
    asset, duplicate = import_image(p, candidate, payload.rights)
    return ok(asset, duplicate=duplicate)

@api.post("/library/{asset_id}/review", tags=["Biblioteca"])
def review(request, asset_id: str, payload: ApprovalIn):
    p = require(request, "approve")
    asset = get_object_or_404(Asset.objects.all() if p.admin else Asset.objects.filter(client=p.client), pk=asset_id)
    if payload.state == "approved" and (not payload.visual_confirmed or not payload.rights_confirmed or not asset.rights):
        raise ServiceError("review_required", "Confirme revisión visual y derechos de uso")
    with transaction.atomic():
        asset.state, asset.reviewed_by = payload.state, p.actor
        asset.save(update_fields=["state", "reviewed_by"])
        audit(p, "image." + payload.state, asset.id)
    return ok(asset_data(asset))

@api.post("/batches", tags=["Lotes"])
def batch_create(request, payload: BatchIn):
    p = require(request, "batch")
    if "search" not in p.permissions:
        raise ServiceError("forbidden", "El lote requiere permiso de búsqueda", 403)
    with transaction.atomic():
        Client.objects.select_for_update().get(pk=p.client.pk)
        if Batch.objects.filter(client=p.client, state__in=["pending", "running"]).count() >= 3:
            raise ServiceError("batch_queue_full", "Cola de lotes completa", 429)
        job = Batch.objects.create(client=p.client, requests=payload.model_dump(),
            permissions=sorted(p.permissions), credential=p.credential)
        audit(p, "batch.create", job.id)
    return ok({"id": job.id, "state": job.state})

@api.get("/batches/{batch_id}", tags=["Lotes"])
def batch_detail(request, batch_id: str):
    p = require(request, "batch")
    job = get_object_or_404(Batch, pk=batch_id, client=p.client)
    return ok({"id": job.id, "state": job.state, "results": job.results, "error_code": job.error_code})

def client_data(c):
    return {"id": c.id, "name": c.name, "active": c.active,
        "profiles": list(c.profiles.values_list("slug", flat=True)), "sources": list(c.sources.values_list("pk", flat=True)),
        **{k: getattr(c, k) for k in ["permissions", "per_minute", "per_day", "storage_limit", "max_concurrent", "configuration"]},
        "day_count": c.day_count if c.day == timezone.now().date() else 0}

def key_data(k):
    return {"id": k.id, "client_id": k.client_id, "client_name": k.client.name, "label": k.label,
        "prefix": k.prefix, "permissions": k.permissions, "revoked": bool(k.revoked_at), "created_at": k.created_at.isoformat()}

@api.get("/admin/summary", tags=["Administración"])
def summary(request):
    require(request, admin=True)
    today = timezone.now().date()
    searches = Search.objects.filter(created_at__date=today)
    root = settings.BM_LIBRARY_ROOT
    try:
        library_ready()
        disk = shutil.disk_usage(root)
        storage = {"available": True, "total": disk.total, "used": disk.used, "free": disk.free,
            "library_used": Asset.objects.aggregate(total=Sum("size"))["total"] or 0, "limit": settings.BM_LIBRARY_LIMIT}
    except (ServiceError, OSError):
        storage = {"available": False, "library_used": 0, "limit": settings.BM_LIBRARY_LIMIT}
    return ok({"active_clients": Client.objects.filter(active=True, operator__isnull=True).count(),
        "queries_today": searches.count(), "verified_images": Asset.objects.filter(state="approved").count(),
        "active_sources": Source.objects.filter(enabled=True, terms_accepted=True).count(),
        "average_ms": round(searches.filter(state="completed").aggregate(avg=Avg("elapsed_ms"))["avg"] or 0),
        "degraded_today": searches.filter(degraded=True).count(), "storage": storage,
        "clients": [client_data(c) for c in Client.objects.filter(operator__isnull=True).prefetch_related("profiles", "sources")[:8]],
        "profiles": list(Profile.objects.values("slug", "name", "description")),
        "sources": list(Source.objects.values("id", "name", "kind", "enabled", "state", "error_code", "last_checked_at")),
        "recent_activity": list(Audit.objects.order_by("-created_at").values("action", "actor", "object_id", "created_at")[:8]),
        "usage": list(searches.values("client__name").annotate(count=Count("id")).order_by("-count")[:10]),
        "recent_errors": list(Audit.objects.filter(action__startswith="error.").order_by("-created_at").values("action", "created_at")[:10])})

@api.get("/admin/clients", tags=["Administración"])
def clients_list(request):
    require(request, admin=True)
    return ok([client_data(c) for c in Client.objects.filter(operator__isnull=True).prefetch_related("profiles", "sources").order_by("name")[:500]])

def save_client(payload, client=None):
    values = payload.model_dump()
    slugs, ids = values.pop("profiles"), values.pop("sources")
    profiles = list(Profile.objects.filter(slug__in=slugs))
    sources = list(Source.objects.filter(pk__in=ids))
    if len(profiles) != len(set(slugs)) or len(sources) != len(set(ids)):
        raise ServiceError("invalid_references", "Perfil o fuente inexistente")
    with transaction.atomic():
        if client:
            for k, v in values.items():
                setattr(client, k, v)
            client.save()
        else:
            client = Client.objects.create(**values)
        client.profiles.set(profiles)
        client.sources.set(sources)
    return client

@api.post("/admin/clients", tags=["Administración"])
def clients_create(request, payload: ClientIn):
    p = require(request, admin=True)
    client = save_client(payload)
    audit(p, "client.create", client.id)
    return ok(client_data(client))

@api.put("/admin/clients/{client_id}", tags=["Administración"])
def clients_update(request, client_id: str, payload: ClientIn):
    p = require(request, admin=True)
    client = get_object_or_404(Client, pk=client_id, operator__isnull=True)
    client = save_client(payload, client)
    audit(p, "client.update", client.id)
    return ok(client_data(client))

@api.get("/admin/credentials", tags=["Administración"])
def keys_list(request):
    require(request, admin=True)
    return ok([key_data(k) for k in Credential.objects.select_related("client").order_by("-created_at")[:500]])

@api.post("/admin/credentials", tags=["Administración"])
def keys_create(request, payload: KeyIn):
    p = require(request, admin=True)
    client = get_object_or_404(Client, pk=payload.client_id, operator__isnull=True, active=True)
    key, raw = issue_key(client, payload.label, payload.permissions)
    audit(p, "credential.create", key.id)
    return ok({**key_data(key), "key_once": raw})

@api.post("/admin/credentials/{key_id}/revoke", tags=["Administración"])
def keys_revoke(request, key_id: str):
    p = require(request, admin=True)
    key = get_object_or_404(Credential, pk=key_id)
    with transaction.atomic():
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        audit(p, "credential.revoke", key.id)
    return ok({"revoked": True})

@api.post("/admin/credentials/{key_id}/rotate", tags=["Administración"])
def keys_rotate(request, key_id: str):
    p = require(request, admin=True)
    with transaction.atomic():
        key = get_object_or_404(Credential.objects.select_for_update(), pk=key_id, revoked_at=None, client__active=True)
        new, raw = issue_key(key.client, key.label, list(set(key.permissions) & set(key.client.permissions)))
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        audit(p, "credential.rotate", key.id)
    return ok({**key_data(new), "key_once": raw})

@api.get("/admin/profiles", tags=["Administración"])
def profiles_list(request):
    require(request, admin=True)
    return ok(list(Profile.objects.values("slug", "name", "description", "rules")))

@api.post("/admin/profiles", tags=["Administración"])
def profiles_create(request, payload: ProfileIn):
    p = require(request, admin=True)
    validate_rules(payload.rules)
    obj = Profile.objects.create(**payload.model_dump())
    audit(p, "profile.create", obj.slug)
    return ok({"slug": obj.slug})

@api.put("/admin/profiles/{slug}", tags=["Administración"])
def profiles_update(request, slug: str, payload: ProfileIn):
    p = require(request, admin=True)
    obj = get_object_or_404(Profile, slug=slug)
    if payload.slug != slug:
        raise ServiceError("immutable_slug", "El identificador del perfil no puede cambiar")
    validate_rules(payload.rules)
    for key, value in payload.model_dump().items():
        setattr(obj, key, value)
    obj.save()
    audit(p, "profile.update", obj.slug)
    return ok({"slug": obj.slug})

@api.get("/admin/sources", tags=["Administración"])
def sources_list(request):
    require(request, admin=True)
    return ok(list(Source.objects.values()))

def validate_source(payload):
    try:
        parsed = urlsplit(payload.base_url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError()
        if payload.trusted_internal:
            if payload.kind != "searxng" or parsed.scheme not in {"http", "https"}:
                raise ValueError()
        elif parsed.scheme != "https" or parsed.port not in {None, 443}:
            raise ValueError()
        if payload.kind == "searxng" and payload.import_allowed:
            raise ValueError()
        if payload.enabled and (not payload.terms_accepted or not payload.usage_notes):
            raise ValueError()
    except ValueError as exc:
        raise ServiceError("invalid_source", "Revise URL, autorización y notas de utilización") from exc

@api.post("/admin/sources", tags=["Administración"])
def sources_create(request, payload: SourceIn):
    p = require(request, admin=True)
    validate_source(payload)
    obj = Source.objects.create(**payload.model_dump())
    audit(p, "source.create", str(obj.id))
    return ok({"id": obj.id})

@api.put("/admin/sources/{source_id}", tags=["Administración"])
def sources_update(request, source_id: int, payload: SourceIn):
    p = require(request, admin=True)
    validate_source(payload)
    obj = get_object_or_404(Source, pk=source_id)
    for key, value in payload.model_dump().items():
        setattr(obj, key, value)
    obj.state, obj.error_code = "unchecked", ""
    obj.save()
    audit(p, "source.update", str(obj.id))
    return ok({"id": obj.id})

@api.post("/admin/sources/{source_id}/check", tags=["Administración"])
def source_test(request, source_id: int):
    p = require(request, admin=True)
    source = get_object_or_404(Source, pk=source_id)
    result = check_source(source)
    audit(p, "source.check", str(source.id))
    return ok(result)

@api.get("/admin/audit", tags=["Administración"])
def audit_list(request, page: int = 1):
    require(request, admin=True)
    if page < 1 or page > 100000:
        raise ServiceError("invalid_page", "Página inválida")
    return ok(list(Audit.objects.order_by("-created_at").values("id", "client__name", "actor", "action", "object_id", "created_at")[(page-1)*50:page*50]), page=page, total=Audit.objects.count())

@api.get("/admin/configuration", tags=["Administración"])
def configuration(request):
    p = require(request, admin=True)
    return ok({"version": "0.1.0", "concurrency": settings.BM_CONCURRENCY,
        "cache_seconds": settings.BM_CACHE_SECONDS, "download_bytes": settings.BM_DOWNLOAD_BYTES,
        "max_pixels": settings.BM_MAX_PIXELS, "library_limit": settings.BM_LIBRARY_LIMIT,
        "mount_required": settings.BM_REQUIRE_MOUNT, "image_quality": settings.BM_IMAGE_QUALITY,
        "operator_client_id": p.client.id, "operator_profiles": list(p.client.profiles.values_list("slug", flat=True)),
        "operator_sources": list(p.client.sources.values_list("id", flat=True))})

@api.put("/admin/operator-sources", tags=["Administración"])
def operator_sources(request, payload: ShareIn):
    p = require(request, admin=True)
    try:
        ids = [int(x) for x in payload.clients]
    except ValueError as exc:
        raise ServiceError("invalid_sources", "Fuentes inválidas") from exc
    if len(ids) > 4 or Source.objects.filter(pk__in=ids).count() != len(set(ids)):
        raise ServiceError("invalid_sources", "Fuentes inexistentes o límite excedido")
    p.client.sources.set(ids)
    p.client.profiles.set(Profile.objects.all())
    audit(p, "operator.sources")
    return ok({"saved": True})

@api.post("/admin/library/{asset_id}/share", tags=["Administración"])
def share_asset(request, asset_id: str, payload: ShareIn):
    p = require(request, admin=True)
    asset = get_object_or_404(Asset, pk=asset_id)
    if Client.objects.filter(pk__in=payload.clients).count() != len(set(payload.clients)):
        raise ServiceError("invalid_clients", "Cliente inexistente")
    with transaction.atomic():
        asset.shared_with.set(payload.clients)
        audit(p, "image.share", asset.id)
    return ok({"shared": True})

@api.get("/admin/library/{asset_id}/shares", tags=["Administración"])
def asset_shares(request, asset_id: str):
    require(request, admin=True)
    asset = get_object_or_404(Asset, pk=asset_id)
    return ok(list(asset.shared_with.values_list("id", flat=True)))

@api.post("/admin/products", tags=["Administración"])
def index_product(request, payload: ProductIn):
    p = require(request, admin=True)
    client = get_object_or_404(Client, pk=payload.client_id)
    source = None
    if payload.source_id:
        source = get_object_or_404(client.sources, pk=payload.source_id, kind="catalog", enabled=True, terms_accepted=True)
    for url in [payload.url, payload.image_url]:
        if url and not web_url(url):
            raise ServiceError("invalid_url", "URL inválida")
    values = payload.model_dump(exclude={"client_id", "source_id"})
    obj = Product.objects.create(client=client, source=source, normalized=normalize(payload.name), **values)
    audit(p, "product.index", obj.id)
    return ok({"id": obj.id})
