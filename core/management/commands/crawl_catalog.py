from urllib.parse import urlsplit
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from scrapy.crawler import CrawlerProcess
from core.models import Source, Client, Product, Audit
from core.security import robots_allowed
from core.search import reserve_source, web_url
from core.rules import normalize
from core.crawler import CatalogSpider

class Command(BaseCommand):
    help = "Index ONE authorized catalog page with JSON-LD Product. No image downloads."

    def add_arguments(self, parser):
        parser.add_argument("--client", required=True)
        parser.add_argument("--source", required=True, type=int)
        parser.add_argument("--url", required=True)

    def handle(self, *args, **options):
        client = Client.objects.get(pk=options["client"], active=True)
        source = client.sources.get(pk=options["source"], kind="catalog", enabled=True, terms_accepted=True)
        host = urlsplit(source.base_url).hostname
        url = options["url"]
        if urlsplit(url).hostname != host:
            raise CommandError("URL does not match authorized source")
        delay = robots_allowed(url)  # Fail closed on robots errors, including unavailable robots.
        reserve_source(source)
        process = CrawlerProcess(settings={"LOG_ENABLED": False, "DOWNLOAD_DELAY": max(delay, source.interval_seconds)})
        crawler = process.create_crawler(CatalogSpider)
        crawler.settings.set("DOWNLOAD_DELAY", max(delay, source.interval_seconds), priority="cmdline")
        process.crawl(crawler, url=url, allowed_host=host)
        process.start()
        rows = crawler.spider.items
        with transaction.atomic():
            for row in rows:
                row["image_url"] = web_url(row["image_url"])
                Product.objects.update_or_create(client=client, source=source, url=row.pop("url"),
                    manufacturer_code=row.pop("manufacturer_code"), defaults={**row, "normalized": normalize(row["name"])})
            Audit.objects.create(client=client, actor="crawler", action="catalog.index")
        self.stdout.write(f"Indexed {len(rows)} products. No image approved or downloaded.")
