"""Bounded provider thumbnails only: no automatic original-image fetch."""
import base64
import binascii
import hashlib
import io
import re
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from django.core.cache import cache
from PIL import Image, ImageOps

from .auth import charge, search_slot
from .errors import ServiceError
from .models import Candidate
from .search import reserve_source, thumbnail_ref
from .security import download

MAX_BYTES = 256 * 1024
MAX_PIXELS = 1024 * 1024
TTL = 300
HOST_LOCKS = [threading.Lock() for _ in range(64)]


def _key(*values):
    return "bm:thumb:" + hashlib.sha256("\0".join(str(v) for v in values).encode()).hexdigest()


def _thumbnail(data):
    if not data or len(data) > MAX_BYTES:
        raise ServiceError("thumbnail_size", "Miniatura fuera de límites")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if (image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "is_animated", False)
                        or min(image.size) < 1 or max(image.size) > 1024 or image.width * image.height > MAX_PIXELS):
                    raise ValueError("thumbnail dimensions")
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                oriented = ImageOps.exif_transpose(image)
                oriented.thumbnail((240, 240), Image.Resampling.LANCZOS)
                rgba = oriented.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
                output = io.BytesIO()
                clean.save(output, "WEBP", quality=70)
                return base64.b64encode(output.getvalue()).decode("ascii")
    except (OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ServiceError("invalid_thumbnail", "Miniatura inválida") from exc


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ServiceError("thumbnail_timeout", "Tiempo de miniaturas agotado")
    return min(4, remaining)


def _robots(url, host, deadline):
    key = _key("robots", host)
    parser = cache.get(key)
    if parser is None:
        raw, _, _ = download("https://" + host + "/robots.txt", max_bytes=128_000,
                             timeout=_remaining(deadline), redirects=0, allowed_host=host)
        parser = RobotFileParser()
        parser.parse(raw.decode("utf-8", errors="replace").splitlines())
        cache.set(key, parser, TTL)
    if not parser.can_fetch("BuscadorMax", url) or (parser.crawl_delay("BuscadorMax") or parser.crawl_delay("*") or 0):
        raise ServiceError("robots_denied", "Miniatura no disponible según las reglas del sitio")


def _fetch(item, deadline):
    cid, client, source, ref, original = item
    # Revalidate the stored reference before any network operation.
    if not ref or thumbnail_ref({"thumbnail_src": ref}, original) != ref:
        return {"id": cid, "state": "missing"}
    key = _key(client, source, ref, original)
    encoded = cache.get(key)
    if isinstance(encoded, str):
        return {"id": cid, "state": "ready", "thumbnail_base64": encoded}
    try:
        _remaining(deadline)
        if ref.startswith("data:"):
            data = base64.b64decode(ref.split(",", 1)[1], validate=True)
        else:
            host = urlsplit(ref).hostname
            host_key = _key("last", host)
            lock = HOST_LOCKS[int(hashlib.sha256(host.encode()).hexdigest()[:8], 16) % len(HOST_LOCKS)]
            if not lock.acquire(timeout=_remaining(deadline)):
                raise ServiceError("thumbnail_busy", "Miniatura ocupada")
            try:
                wait = 2 - (time.monotonic() - cache.get(host_key, 0))
                if wait > 0:
                    if wait >= _remaining(deadline):
                        raise ServiceError("thumbnail_timeout", "Tiempo de miniaturas agotado")
                    time.sleep(wait)
                _robots(ref, host, deadline)
                cache.set(host_key, time.monotonic(), 60)
                data, mime, _ = download(ref, max_bytes=MAX_BYTES, timeout=_remaining(deadline),
                                         redirects=0, allowed_host=host)
                if mime not in {"image/jpeg", "image/png", "image/webp", "application/octet-stream"}:
                    raise ServiceError("invalid_thumbnail", "Formato no admitido")
            finally:
                lock.release()
        encoded = _thumbnail(data)
        cache.set(key, encoded, TTL)
        return {"id": cid, "state": "ready", "thumbnail_base64": encoded}
    except (ServiceError, ValueError, binascii.Error, OSError):
        return {"id": cid, "state": "unavailable"}


def thumbnails(principal, ids):
    """One authenticated request for at most ten candidates, bounded workers/bytes."""
    ids = list(dict.fromkeys(ids))
    if not ids or len(ids) > 10:
        raise ServiceError("invalid_batch", "Máximo diez miniaturas")
    rows = {c.id: c for c in Candidate.objects.select_related("search", "source").filter(
        id__in=ids, search__client=principal.client, search__kind="images",
        search__state="completed").exclude(classification="excluded")}
    if len(rows) != len(ids):
        raise ServiceError("not_found", "Candidato inexistente", 404)
    sources = {s.pk: s for s in principal.client.sources.filter(enabled=True, terms_accepted=True)}
    if any(rows[cid].source_id not in sources for cid in ids):
        raise ServiceError("source_disabled", "Fuente no autorizada", 403)
    results = {}
    tasks = []
    for cid in ids:
        c = rows[cid]
        if not c.thumbnail_ref:
            results[cid] = {"id": cid, "state": "missing"}
        else:
            tasks.append((cid, principal.client.id, c.source_id, c.thumbnail_ref, c.image_url))
    if tasks:
        # Keep the existing per-client request quota, one unit per candidate.
        with search_slot(principal.client):
            for _ in tasks:
                charge(principal.client)
            for sid in sorted({x[2] for x in tasks}):
                try:
                    reserve_source(sources[sid])
                except ServiceError as exc:
                    if exc.code == "source_cooldown":
                        raise ServiceError("thumbnail_cooldown", "Fuente en espera; reintentá en unos segundos", 429) from exc
                    raise
            deadline = time.monotonic() + 24
            # No DB access from worker threads. Global request slot stays held.
            with ThreadPoolExecutor(max_workers=2) as workers:
                for result in workers.map(lambda item: _fetch(item, deadline), tasks):
                    results[result["id"]] = result
    return [results[cid] for cid in ids]
