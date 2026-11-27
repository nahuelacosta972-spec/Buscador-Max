"""Small bounded downloader with DNS pinning and verified TLS, no ambient proxies."""
import http.client
import ipaddress
import socket
import ssl
import time
import threading
from contextlib import suppress
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser
from django.conf import settings
from .errors import ServiceError

def destination(url, allowed_host=None):
    try:
        p = urlsplit(url)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.fragment:
            raise ValueError()
        if p.port not in (None, 443) or len(url) > 2000:
            raise ValueError()
        host = p.hostname.encode("idna").decode("ascii")
        if allowed_host and host != allowed_host:
            raise ValueError()
        addresses = list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
        if not addresses or any(not ipaddress.ip_address(x).is_global for x in addresses):
            raise ValueError()
        return host, addresses[0], p.path or "/", p.query
    except (ValueError, UnicodeError, OSError) as exc:
        raise ServiceError("unsafe_destination", "Destino no permitido o DNS no disponible") from exc

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, hostname, address, timeout):
        super().__init__(hostname, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise

def download(url, max_bytes=None, timeout=None, redirects=2, allowed_host=None):
    limit = max_bytes or settings.BM_DOWNLOAD_BYTES
    deadline = time.monotonic() + (timeout or settings.BM_TIMEOUT)
    for hop in range(redirects + 1):
        host, address, path, query = destination(url, allowed_host)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ServiceError("download_timeout", "Tiempo de descarga agotado")
        connection = PinnedHTTPS(host, address, remaining)
        def expire(connection=connection):
            if connection.sock:
                with suppress(OSError):
                    connection.sock.shutdown(socket.SHUT_RDWR)
            connection.close()
        timer = threading.Timer(remaining, expire)
        timer.daemon = True
        timer.start()
        try:
            connection.request("GET", path + ("?" + query if query else ""), headers={
                "User-Agent": "BuscadorMax/0.1", "Accept": "*/*", "Accept-Encoding": "identity"})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if hop == redirects or not location:
                    raise ServiceError("redirect_limit", "Redirección no permitida")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ServiceError("source_http_error", "La fuente rechazó o no pudo responder")
            length = response.getheader("Content-Length")
            if length and (not length.isdigit() or int(length) > limit):
                raise ServiceError("download_too_large", "Archivo demasiado grande")
            chunks, size = [], 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ServiceError("download_timeout", "Tiempo de descarga agotado")
                if connection.sock:
                    connection.sock.settimeout(remaining)
                # read1 returns after one underlying read, so a trickling body cannot reset
                # the deadline indefinitely inside a buffered read of a large block.
                reader = getattr(response, "read1", response.read)
                chunk = reader(min(65536, limit + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ServiceError("download_too_large", "Archivo demasiado grande")
                chunks.append(chunk)
            if time.monotonic() > deadline:
                raise ServiceError("download_timeout", "Tiempo de descarga agotado")
            if length and size != int(length):
                raise ServiceError("incomplete_download", "Descarga incompleta")
            return b"".join(chunks), response.getheader("Content-Type", "").split(";")[0], url
        except (OSError, http.client.HTTPException) as exc:
            raise ServiceError("download_failed", "No se pudo descargar desde la fuente") from exc
        finally:
            timer.cancel()
            connection.close()
    raise ServiceError("redirect_limit", "Redirección no permitida")

def robots_allowed(url):
    host, _, _, _ = destination(url)
    data, _, _ = download("https://" + host + "/robots.txt", max_bytes=256_000, redirects=0, allowed_host=host)
    parser = RobotFileParser()
    parser.parse(data.decode("utf-8", errors="replace").splitlines())
    if not parser.can_fetch("BuscadorMax", url):
        raise ServiceError("robots_denied", "robots.txt no permite esta consulta")
    return max(parser.crawl_delay("BuscadorMax") or parser.crawl_delay("*") or 0, 0)
