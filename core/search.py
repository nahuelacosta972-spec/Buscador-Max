import hashlib
import re
import json
import time
from datetime import timedelta
from urllib.parse import urlsplit
import httpx
from django.conf import settings
from django.db import transaction, connection
from django.utils import timezone
from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank
from .models import Search, Candidate, Product, Source
from .rules import normalize, classify, measurement
from .auth import charge, search_slot, audit
from .errors import ServiceError
from .security import download, robots_allowed

def web_url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return ""
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else ""
    except ValueError:
        return ""

def thumbnail_ref(row, original):
    # Only explicitly supplied thumbnail fields, never img_src or page URL.
    for field in ("thumbnail_src", "thumbnail", "thumbnail_url"):
        value = row.get(field)
        if not isinstance(value, str) or value == original:
            continue
        if web_url(value):
            try:
                a, b = urlsplit(value), urlsplit(original)
                if a.fragment or a.port not in (None, 443):
                    continue
                if (a.hostname, a.path, a.query) == (b.hostname, b.path, b.query):
                    continue
                return value
            except ValueError:
                continue
        if len(value) <= 48_000 and re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}", value):
            return value
    return ""


def reserve_source(source):
    with transaction.atomic():
        source = Source.objects.select_for_update().get(pk=source.pk)
        now = timezone.now()
        if not source.enabled or not source.terms_accepted:
            raise ServiceError("source_disabled", "Fuente no autorizada")
        if source.last_request_at and (now - source.last_request_at).total_seconds() < source.interval_seconds:
            raise ServiceError("source_cooldown", "Fuente en intervalo de espera")
        source.last_request_at = now
        source.save(update_fields=["last_request_at"])

def metasearch(source, query, kind):
    base = source.base_url.rstrip("/")
    params = {"q": " ".join([query["name"], query.get("brand", ""), query.get("manufacturer_code", ""),
               query.get("barcode", ""), *[str(v) for v in query.get("attributes", {}).values()]]),
              "format": "json", "categories": "images" if kind == "images" else "general", "language": "es"}
    if source.trusted_internal:
        # Only an administrator may configure this explicit exception for the local engine.
        deadline = time.monotonic() + settings.BM_TIMEOUT
        with httpx.Client(timeout=settings.BM_TIMEOUT, trust_env=False, follow_redirects=False) as client:
            with client.stream("GET", base + "/search", params=params) as response:
                if response.status_code != 200:
                    raise ServiceError("source_http_error", "Motor no disponible")
                data = bytearray()
                for chunk in response.iter_bytes():
                    if time.monotonic() > deadline:
                        raise ServiceError("source_timeout", "Tiempo de consulta agotado")
                    data.extend(chunk)
                    if len(data) > 2_000_000:
                        raise ServiceError("source_response_limit", "Respuesta demasiado grande")
        payload = json.loads(data)
    else:
        from urllib.parse import urlencode
        payload = json.loads(download(base + "/search?" + urlencode(params), max_bytes=2_000_000, redirects=0)[0])
    if not isinstance(payload, dict) or not isinstance(payload.get("results", []), list):
        raise ServiceError("source_invalid_response", "Respuesta de fuente inválida")
    results = []
    for row in payload.get("results", [])[:100]:
        if not isinstance(row, dict):
            continue
        image_url = web_url(row.get("img_src", ""))
        url = web_url(row.get("url", ""))
        if kind == "images" and not image_url:
            continue
        if not url:
            continue
        results.append({"title": str(row.get("title", ""))[:500], "url": url,
                        "image_url": image_url, "thumbnail_ref": thumbnail_ref(row, image_url) if kind == "images" else "",
                        "attributes": {}, "source": source})
    # Do not persist upstream error text; it may contain private engine configuration.
    failures = bool(payload.get("unresponsive_engines"))
    return results, failures

def check_source(source):
    try:
        reserve_source(source)
        if source.kind == "catalog":
            robots_allowed(source.base_url)
        else:
            _, partial = metasearch(source, {"name": "producto de prueba", "attributes": {}}, "products")
            if partial:
                raise ServiceError("engine_partial", "Algunos motores no respondieron")
        Source.objects.filter(pk=source.pk).update(state="operational", error_code="", last_checked_at=timezone.now())
        return {"state": "operational"}
    except (ServiceError, ValueError, httpx.HTTPError) as exc:
        code = exc.code if isinstance(exc, ServiceError) else "source_unavailable"
        Source.objects.filter(pk=source.pk).update(state="degraded", error_code=code, last_checked_at=timezone.now())
        return {"state": "degraded", "error_code": code}

def local_results(client, query, kind):
    rows = Product.objects.filter(client=client)
    if query.get("barcode"):
        rows = rows.filter(barcode=query["barcode"])
    elif query.get("manufacturer_code"):
        rows = rows.filter(manufacturer_code=query["manufacturer_code"])
    elif connection.vendor == "postgresql":
        search_query = SearchQuery(normalize(query["name"]), config="simple")
        vector = SearchVector("normalized", config="simple")
        rows = rows.annotate(document=vector, rank=SearchRank(vector, search_query)).filter(document=search_query).order_by("-rank")
    else:
        for token in normalize(query["name"]).split()[:10]:
            rows = rows.filter(normalized__icontains=token)
    # Do not use stale indexed products from disabled or unauthorized sources.
    from django.db.models import Q
    allowed = client.sources.filter(enabled=True, terms_accepted=True).values_list("pk", flat=True)
    rows = rows.filter(Q(source=None) | Q(source_id__in=allowed))
    result = []
    for p in rows.select_related("source")[:100]:
        if kind == "images" and not p.image_url:
            continue
        result.append({"title": p.name, "brand": p.brand, "attributes": p.attributes,
                       "url": p.url, "image_url": p.image_url, "source": p.source,
                       "manufacturer_code": p.manufacturer_code, "barcode": p.barcode})
    return result

def candidate_data(c):
    return {"id": c.id, "title": c.title, "url": c.url, "image_url": c.image_url,
            "source_id": c.source_id, "attributes": c.attributes, "score": c.score,
            "classification": c.classification, "reasons": c.reasons, "verified": False,
            "has_thumbnail": bool(c.thumbnail_ref)}

def search_data(search):
    return {"id": search.id, "kind": search.kind, "state": search.state, "degraded": search.degraded,
            "cache_hit": search.cache_hit, "elapsed_ms": search.elapsed_ms,
            "sources": search.source_states, "candidates": [candidate_data(c) for c in search.candidates.order_by("-score")]}

def perform_search(principal, query, kind="products"):
    client = principal.client
    if "search" not in principal.permissions:
        raise ServiceError("forbidden", "Sin permiso de búsqueda", 403)
    if not client.active:
        raise ServiceError("client_suspended", "Cliente suspendido", 403)
    profile = client.profiles.filter(slug=query["profile"]).first()
    if not profile:
        raise ServiceError("profile_forbidden", "Perfil no autorizado", 403)
    rules = profile.rules
    attrs = query.get("attributes", {})
    if set(attrs) - set(rules.get("attributes", {})):
        raise ServiceError("unknown_attribute", "Atributo no definido en el perfil")
    for key, spec in rules.get("attributes", {}).items():
        if spec.get("required") and key not in attrs:
            raise ServiceError("required_attribute", "Falta atributo obligatorio: " + key)
        if key in attrs and spec.get("type") == "measure" and not measurement(attrs[key], spec.get("dimension")):
            raise ServiceError("invalid_measurement", "Medida inválida: " + key)
    sources = list(client.sources.filter(enabled=True, terms_accepted=True).order_by("pk")[:4])
    signature = {"ranking_version": 3, "query": query, "kind": kind, "rules": rules,
                 "sources": [(s.id, s.base_url, s.kind, s.trusted_internal) for s in sources],
                 "configuration": client.configuration,
                 "index_count": Product.objects.filter(client=client).count(),
                 "index_latest": str(Product.objects.filter(client=client).order_by("-updated_at").values_list("updated_at", flat=True).first())}
    fingerprint = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    charge(client)
    start = time.monotonic()
    with search_slot(client):
        previous = Search.objects.filter(client=client, fingerprint=fingerprint, degraded=False, state="completed",
            cache_hit=False, created_at__gte=timezone.now() - timedelta(seconds=client.configuration.get("cache_seconds", settings.BM_CACHE_SECONDS))).order_by("-created_at").first()
        record = Search.objects.create(client=client, profile=profile, kind=kind, query=query, fingerprint=fingerprint)
        try:
            if previous:
                Candidate.objects.bulk_create([Candidate(search=record, source=c.source, title=c.title, url=c.url,
                    image_url=c.image_url, thumbnail_ref=c.thumbnail_ref, attributes=c.attributes, score=c.score, classification=c.classification, reasons=c.reasons)
                    for c in previous.candidates.all()])
                record.cache_hit = True
                record.source_states = previous.source_states
            else:
                results = local_results(client, query, kind)
                states = [{"name": "Índice local", "state": "operational", "count": len(results)}]
                for source in sources:
                    if source.kind != "searxng":
                        continue
                    try:
                        reserve_source(source)
                        rows, partial = metasearch(source, query, kind)
                        results.extend(rows)
                        state = "degraded" if partial else "operational"
                        states.append({"name": source.name, "state": state, "count": len(rows)})
                        Source.objects.filter(pk=source.pk).update(state=state, error_code="engine_partial" if partial else "", last_checked_at=timezone.now())
                    except (ServiceError, httpx.HTTPError, ValueError, TypeError) as exc:
                        code = exc.code if isinstance(exc, ServiceError) else "source_unavailable"
                        states.append({"name": source.name, "state": "degraded", "error_code": code})
                        Source.objects.filter(pk=source.pk).update(state="degraded", error_code=code, last_checked_at=timezone.now())
                seen, ranked = set(), []
                for row in results:
                    identity = row.get("image_url") if kind == "images" else row.get("url")
                    identity = identity or (row["title"], json.dumps(row.get("attributes", {}), sort_keys=True))
                    if identity in seen:
                        continue
                    seen.add(identity)
                    rank = classify(query, row, rules)
                    ranked.append((row, rank))
                ranked.sort(key=lambda x: (x[1]["classification"] != "excluded", x[1]["score"]), reverse=True)
                Candidate.objects.bulk_create([Candidate(search=record, source=row.get("source"), title=row["title"],
                    url=row.get("url", ""), image_url=row.get("image_url", ""), thumbnail_ref=row.get("thumbnail_ref", ""), attributes=row.get("attributes", {}), **rank)
                    for row, rank in ranked[:query.get("limit", 20)]])
                record.source_states = states
                record.degraded = any(s["state"] == "degraded" for s in states)
            record.state = "completed"
            record.elapsed_ms = round((time.monotonic() - start) * 1000)
            record.save()
            audit(principal, "search." + kind, record.id)
            return search_data(record)
        except Exception:
            record.state = "failed"
            record.save(update_fields=["state"])
            raise
