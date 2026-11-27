import socket
from types import SimpleNamespace
import pytest
from core.security import destination, download, robots_allowed
from core.errors import ServiceError

@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://example.invalid/image", "https://user:pass@example.invalid/x",
    "https://example.invalid:8443/x", "https://example.invalid/x#fragment"])
def test_unsafe_url_schemes_and_authorities(url):
    with pytest.raises(ServiceError):
        destination(url)

@pytest.mark.parametrize("address", ["127.0.0.1", "::1", "192.0.2.1", "169.254.169.254", "10.0.0.1", "::ffff:127.0.0.1"])
def test_nonpublic_destinations_rejected(monkeypatch, address):
    # All values are standard loopback, documentation or synthetic blocked-network fixtures.
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(None, None, None, None, (address, 443))])
    with pytest.raises(ServiceError):
        destination("https://catalog.example.invalid/photo")

def synthetic_public(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(None, None, None, None, ("192.0.2.1", 443))])
    # The documentation address acts as a public address ONLY within this isolated mock.
    monkeypatch.setattr("core.security.ipaddress.ip_address", lambda value: SimpleNamespace(is_global=True))

def test_connection_pins_resolved_address(monkeypatch):
    synthetic_public(monkeypatch)
    seen = []
    class Connection:
        sock = None
        def __init__(self, host, address, timeout):
            seen.append((host, address))
        def request(self, method, path, headers):
            assert path == "/photo?q=1"
            assert "Authorization" not in headers
        def getresponse(self):
            return SimpleNamespace(status=200, getheader=lambda key, default=None: default,
                                   read=lambda n: b"")
        def close(self):
            pass
    monkeypatch.setattr("core.security.PinnedHTTPS", Connection)
    assert download("https://catalog.example.invalid/photo?q=1")[0] == b""
    assert seen == [("catalog.example.invalid", "192.0.2.1")]

def test_redirect_is_revalidated(monkeypatch):
    synthetic_public(monkeypatch)
    calls = []
    class Connection:
        sock = None
        def __init__(self, *a):
            calls.append(a)
        def request(self, *a, **kw):
            pass
        def getresponse(self):
            return SimpleNamespace(status=302, getheader=lambda key, default=None: "file:///etc/passwd")
        def close(self):
            pass
    monkeypatch.setattr("core.security.PinnedHTTPS", Connection)
    with pytest.raises(ServiceError, match="Destino"):
        download("https://catalog.example.invalid/photo")
    assert len(calls) == 1

def test_response_stream_limit(monkeypatch):
    synthetic_public(monkeypatch)
    class Connection:
        sock = None
        def __init__(self, *a):
            pass
        def request(self, *a, **kw):
            pass
        def getresponse(self):
            return SimpleNamespace(status=200, getheader=lambda k, default=None: default, read=lambda n: b"x" * n)
        def close(self):
            pass
    monkeypatch.setattr("core.security.PinnedHTTPS", Connection)
    with pytest.raises(ServiceError, match="grande"):
        download("https://catalog.example.invalid/photo", max_bytes=10)

def test_robots_fail_closed_and_denial(monkeypatch):
    monkeypatch.setattr("core.security.destination", lambda url: ("catalog.example.invalid", "192.0.2.1", "/", ""))
    monkeypatch.setattr("core.security.download", lambda *a, **k: (b"User-agent: *\nDisallow: /private\n", "text/plain", a[0]))
    assert robots_allowed("https://catalog.example.invalid/public") == 0
    with pytest.raises(ServiceError):
        robots_allowed("https://catalog.example.invalid/private/photo")

def test_incomplete_content_length_is_rejected(monkeypatch):
    synthetic_public(monkeypatch)
    class Connection:
        sock = None
        def __init__(self, *args):
            self.parts = iter([b"abc", b""])
        def request(self, *args, **kwargs):
            pass
        def getresponse(self):
            return SimpleNamespace(status=200, getheader=lambda key, default=None: "10" if key == "Content-Length" else default,
                                   read=lambda n: next(self.parts))
        def close(self):
            pass
    monkeypatch.setattr("core.security.PinnedHTTPS", Connection)
    with pytest.raises(ServiceError) as error:
        download("https://catalog.example.invalid/photo")
    assert error.value.code == "incomplete_download"

def test_total_download_deadline(monkeypatch):
    import time
    synthetic_public(monkeypatch)
    class Connection:
        sock = None
        def __init__(self, *args):
            pass
        def request(self, *args, **kwargs):
            pass
        def getresponse(self):
            def slow_read(n):
                time.sleep(.03)
                return b"x"
            return SimpleNamespace(status=200, getheader=lambda key, default=None: default, read=slow_read)
        def close(self):
            pass
    monkeypatch.setattr("core.security.PinnedHTTPS", Connection)
    with pytest.raises(ServiceError) as error:
        download("https://catalog.example.invalid/photo", timeout=.01)
    assert error.value.code == "download_timeout"

def test_jsonld_extraction_without_network():
    from scrapy.http import HtmlResponse
    from core.crawler import extract_products
    body = b'<html><script type="application/ld+json">{"@type":"Product","name":"Producto ficticio","brand":{"name":"Marca ejemplo"},"image":"/photo.png","mpn":"DEMO-001"}</script></html>'
    rows = extract_products(HtmlResponse(url="https://catalog.example.invalid/item", body=body, encoding="utf-8"))
    assert len(rows) == 1 and rows[0]["brand"] == "Marca ejemplo"
    assert rows[0]["image_url"] == "https://catalog.example.invalid/photo.png"
