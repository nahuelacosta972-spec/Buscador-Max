"""A single-page, JSON-LD Product extractor. No link following or ambient network access."""
import json
import scrapy
from scrapy.http import HtmlResponse
from twisted.internet.threads import deferToThread
from .security import download

class SafeDownloadHandler:
    @classmethod
    def from_crawler(cls, crawler):
        return cls()

    def download_request(self, request, spider=None):
        def fetch():
            body, _, url = download(request.url, max_bytes=1_000_000, redirects=0,
                                     allowed_host=request.meta.get("allowed_host"))
            return HtmlResponse(url=url, body=body, encoding="utf-8", request=request)
        return deferToThread(fetch)

    def close(self):
        pass

def extract_products(response):
    results = []
    for text in response.css('script[type="application/ld+json"]::text').getall():
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            continue
        stack = parsed if isinstance(parsed, list) else [parsed]
        for entry in stack[:100]:
            if not isinstance(entry, dict):
                continue
            if "@graph" in entry and isinstance(entry["@graph"], list):
                stack.extend(entry["@graph"][:100])
            if entry.get("@type") != "Product" or not isinstance(entry.get("name"), str):
                continue
            brand = entry.get("brand", "")
            if isinstance(brand, dict):
                brand = brand.get("name", "")
            image = entry.get("image", "")
            if isinstance(image, list):
                image = image[0] if image else ""
            if isinstance(image, dict):
                image = image.get("url", "")
            results.append({"name": entry["name"][:500], "brand": str(brand)[:120],
                "image_url": response.urljoin(image) if isinstance(image, str) else "",
                "url": response.url, "barcode": str(entry.get("gtin13", entry.get("gtin", "")))[:80],
                "manufacturer_code": str(entry.get("mpn", ""))[:100]})
    return results[:50]

class CatalogSpider(scrapy.Spider):
    name = "authorized_catalog"
    custom_settings = {
        "ROBOTSTXT_OBEY": True, "CONCURRENT_REQUESTS": 1, "DOWNLOAD_DELAY": 2,
        "DOWNLOAD_TIMEOUT": 12, "DOWNLOAD_MAXSIZE": 1_000_000,
        "REDIRECT_ENABLED": False, "RETRY_ENABLED": False, "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False, "REMOTE_CONTROL_ENABLED": False,
        "DOWNLOAD_VERIFY_CERTIFICATES": True, "LOG_ENABLED": False,
        "USER_AGENT": "BuscadorMax/0.1", "CLOSESPIDER_PAGECOUNT": 2,
        "DOWNLOAD_HANDLERS": {"https": "core.crawler.SafeDownloadHandler", "http": None},
    }

    def __init__(self, url, allowed_host, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.page_url, self.host = url, allowed_host
        self.items = []

    async def start(self):
        yield scrapy.Request(self.page_url, meta={"allowed_host": self.host})

    def parse(self, response):
        for row in extract_products(response):
            self.items.append(row)
            yield row
