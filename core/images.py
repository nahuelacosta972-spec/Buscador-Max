import fcntl
import hashlib
import io
import os
import shutil
import warnings
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageOps, UnidentifiedImageError
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Q
from .models import Asset, Source
from .security import download, robots_allowed
from .search import reserve_source
from .errors import ServiceError
from .auth import audit

def library_ready():
    root = settings.BM_LIBRARY_ROOT
    if not root.is_dir() or root.is_symlink() or (settings.BM_REQUIRE_MOUNT and not os.path.ismount(root)):
        raise ServiceError("library_unmounted", "Biblioteca no disponible; escritura bloqueada", 503)
    return root

def accessible_assets(principal):
    if principal.admin:
        return Asset.objects.all()
    return Asset.objects.filter(Q(client=principal.client) | Q(shared_with=principal.client)).distinct()

def asset_data(asset):
    return {"id": asset.id, "title": asset.title, "source_url": asset.source_url,
        "sha256": asset.sha256, "original_sha256": asset.original_sha256,
        "size": asset.size, "width": asset.width, "height": asset.height, "rights": asset.rights,
        "state": asset.state, "created_at": asset.created_at.isoformat(),
        "preview_url": "/api/v1/library/" + asset.id + "/thumbnail"}

def asset_path(asset, thumbnail=False):
    root = library_ready()
    return root / asset.client_id / (asset.sha256 + (".thumb.webp" if thumbnail else ".webp"))

@contextmanager
def storage_lock():
    root = library_ready()
    path = root / ".write.lock"
    # Single writer across HTTP workers/processes; never create root/mount directories here.
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ServiceError("storage_busy", "Biblioteca ocupada", 429) from exc
        library_ready()
        yield root
    finally:
        os.close(descriptor)

def normalize_image(data):
    Image.MAX_IMAGE_PIXELS = settings.BM_MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "is_animated", False):
                    raise ValueError("format")
                if image.width * image.height > settings.BM_MAX_PIXELS or min(image.size) < 16:
                    raise ValueError("dimensions")
                image.verify()
            with Image.open(io.BytesIO(data)) as original:
                original.load()
                image = ImageOps.exif_transpose(original).convert("RGBA" if "A" in original.getbands() else "RGB")
                width, height = image.size
                output, thumb = io.BytesIO(), io.BytesIO()
                image.save(output, "WEBP", quality=settings.BM_IMAGE_QUALITY, method=4)
                image.thumbnail((240, 240))
                image.save(thumb, "WEBP", quality=80)
                return output.getvalue(), thumb.getvalue(), width, height
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ServiceError("invalid_image", "Contenido, formato o dimensiones de imagen inválidos") from exc

def import_image(principal, candidate, rights):
    if candidate.search.client_id != principal.client.id:
        raise ServiceError("not_found", "Candidato inexistente", 404)
    url = candidate.image_url
    host = urlsplit(url).hostname
    allowed = [s for s in principal.client.sources.filter(kind="catalog", enabled=True,
        terms_accepted=True, import_allowed=True) if urlsplit(s.base_url).hostname == host]
    if not allowed or not host:
        raise ServiceError("import_not_allowed", "La fuente de la imagen no tiene permiso de importación", 403)
    source = allowed[0]
    with storage_lock() as root:
        client = principal.client
        required = settings.BM_DOWNLOAD_BYTES * 3
        current = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())
        used = Asset.objects.filter(client=client).aggregate(total=Sum("size"))["total"] or 0
        if current + required > settings.BM_LIBRARY_LIMIT or used + required > client.storage_limit:
            raise ServiceError("storage_limit", "Límite de almacenamiento alcanzado", 409)
        if shutil.disk_usage(root).free - required < settings.BM_DISK_RESERVE:
            raise ServiceError("disk_reserve", "Reserva de espacio insuficiente", 409)
        delay = robots_allowed(url)
        if delay > source.interval_seconds:
            Source.objects.filter(pk=source.pk).update(interval_seconds=min(int(delay) + 1, 86400))
        source.refresh_from_db()
        reserve_source(source)
        data, mime, final_url = download(url, allowed_host=host, redirects=0)
        if mime not in {"image/jpeg", "image/png", "image/webp", "application/octet-stream"}:
            raise ServiceError("invalid_image", "Tipo de contenido no permitido")
        original_hash = hashlib.sha256(data).hexdigest()
        duplicate = Asset.objects.filter(client=client, original_sha256=original_hash).first()
        if duplicate:
            audit(principal, "image.duplicate", duplicate.id)
            return asset_data(duplicate), True
        normalized, thumbnail, width, height = normalize_image(data)
        sha = hashlib.sha256(normalized).hexdigest()
        size = len(normalized) + len(thumbnail)
        if current + size > settings.BM_LIBRARY_LIMIT or used + size > client.storage_limit:
            raise ServiceError("storage_limit", "Límite de almacenamiento alcanzado", 409)
        directory = root / client.id
        if directory.is_symlink():
            raise ServiceError("unsafe_storage", "Ruta de biblioteca inválida", 503)
        directory.mkdir(mode=0o700, exist_ok=True)
        # Never overwrite: normalized duplicates can share content inside the same tenant.
        for suffix, content in [(".webp", normalized), (".thumb.webp", thumbnail)]:
            path = directory / (sha + suffix)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            except FileExistsError:
                if path.is_symlink() or hashlib.sha256(path.read_bytes()).digest() != hashlib.sha256(content).digest():
                    raise ServiceError("storage_integrity", "No coincide la integridad del archivo", 503)
                continue
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        with transaction.atomic():
            asset = Asset.objects.create(client=client, candidate=candidate, title=candidate.title,
                source_url=final_url, sha256=sha, original_sha256=original_hash, size=size,
                width=width, height=height, rights=rights)
            audit(principal, "image.import", asset.id)
        return asset_data(asset), False
