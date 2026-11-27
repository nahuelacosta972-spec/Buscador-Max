import os
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.conf import settings
from core.images import library_ready

class Command(BaseCommand):
    help = "Read-only checks. Refuses to reuse an unrelated prototype database."

    def add_arguments(self, parser):
        parser.add_argument("--allow-sqlite", action="store_true")

    def handle(self, *args, **options):
        if connection.vendor != "postgresql" and not options["allow_sqlite"]:
            raise CommandError("PostgreSQL required for an installed service")
        tables = set(connection.introspection.table_names())
        allowed = ("core_", "django_", "auth_")
        if any(not name.startswith(allowed) for name in tables):
            raise CommandError("Unrelated tables found. Use a NEW dedicated database; no changes performed")
        root = library_ready()
        if not os.access(root, os.R_OK | os.W_OK | os.X_OK):
            raise CommandError("Library permissions insufficient")
        if len(settings.SECRET_KEY) < 40:
            raise CommandError("Secret key must contain at least 40 random characters")
        if not settings.BM_REQUIRE_MOUNT and not options["allow_sqlite"]:
            raise CommandError("Mount protection must be enabled for installation")
        self.stdout.write("PREFLIGHT_OK: database dedicated; library available; configuration valid. No services changed.")
