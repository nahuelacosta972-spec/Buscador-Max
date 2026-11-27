"""Transient, authenticated previews; never import or persist remote originals."""
import base64
import io
import warnings
from urllib.parse import urlsplit
from PIL import Image, ImageOps, UnidentifiedImageError
from django.conf import settings
from .auth import charge, search_slot
from .errors import ServiceError
from .search import reserve_source, web_url
from .security import download, robots_allowed


def preview_bytes(data):
    """Verify the original, then return an EXIF-oriented, bounded thumbnail."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"} or getattr(image, "is_animated", False):
                    raise ValueError("format")
                if image.width * image.height > settings.BM_MAX_PIXELS or min(image.size) < 16:
                    raise ValueError("dimensions")
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                oriented = ImageOps.exif_transpose(image)
                width, height = oriented.size
                oriented.thumbnail((384, 384), Image.Resampling.LANCZOS)
                # Fresh canvas: do not retain EXIF, GPS or other source metadata.
                rgba = oriented.convert("RGBA")
                clean = Image.new("RGB", rgba.size, "white")
                clean.paste(rgba, mask=rgba.getchannel("A"))
                output = io.BytesIO()
                clean.save(output, "WEBP", quality=80)
                return {"width": width, "height": height,
                        "thumbnail_base64": base64.b64encode(output.getvalue()).decode("ascii")}
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise ServiceError("invalid_image", "Imagen inválida o fuera de los límites") from exc


def candidate_preview(principal, candidate):
    if candidate.search.client_id != principal.client.id:
        raise ServiceError("not_found", "Candidato inexistente", 404)
    if candidate.search.kind != "images" or candidate.search.state != "completed":
        raise ServiceError("preview_unavailable", "La búsqueda no contiene una imagen disponible", 404)
    if not candidate.source_id or not web_url(candidate.image_url):
        raise ServiceError("preview_unavailable", "Imagen o fuente no disponible", 404)
    source = principal.client.sources.filter(pk=candidate.source_id, enabled=True,
                                              terms_accepted=True).first()
    if not source:
        raise ServiceError("source_disabled", "Fuente no autorizada para este cliente", 403)
    # Charge every outbound preview, including errors. Reuse global and tenant slots
    # and the source cooldown; never accept a destination from the request.
    charge(principal.client)
    with search_slot(principal.client):
        reserve_source(source)
        url = candidate.image_url
        host = urlsplit(url).hostname
        delay = robots_allowed(url)
        if delay:
            # Do not fetch immediately from hosts requiring a crawl delay.
            raise ServiceError("preview_crawl_delay", "La fuente exige un intervalo; consultá la procedencia")
        data, mime, _ = download(url, allowed_host=host, redirects=0)
        if mime not in {"image/jpeg", "image/png", "image/webp", "application/octet-stream"}:
            raise ServiceError("invalid_image", "Tipo de contenido no permitido")
        return preview_bytes(data)
