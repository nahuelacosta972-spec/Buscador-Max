#!/usr/bin/env python3
"""Small offline smoke test using installed runtime dependencies only.

Uses a temporary SQLite database and mocked sources, never installation config.
Full PostgreSQL and browser validation remains separate (validate_isolated.py).
"""
import base64
import io
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="bm-gallery-validation-") as tmp:
        root = Path(tmp)
        for key in list(os.environ):
            if key.startswith("BM_"):
                del os.environ[key]
        os.environ.update({
            "DJANGO_SETTINGS_MODULE": "buscadormax.settings",
            "BM_TESTING": "1",
            "BM_SECRET_KEY": secrets.token_urlsafe(48),
            "BM_DATABASE_URL": "sqlite:///" + str(root / "test.sqlite3"),
            "BM_ALLOWED_HOSTS": "testserver",
            "BM_SESSION_HTTPS": "0",
            "BM_REQUIRE_MOUNT": "0",
            "BM_LIBRARY_ROOT": str(root / "library"),
            "BM_STATIC_ROOT": str(root / "static"),
        })
        (root / "library").mkdir()
        (root / "static").mkdir()
        sys.path.insert(0, str(ROOT))
        import django
        django.setup()
        from django.core.management import call_command
        from django.db import connection
        from django.test import Client as HTTP
        from django.contrib.auth import get_user_model
        from PIL import Image
        from core.auth import issue_key
        from core.models import Asset, Candidate, Client, Operator, Profile, Search, Source
        from core.rules import classify
        from core.errors import ServiceError

        assert connection.vendor == "sqlite"
        assert Path(connection.settings_dict["NAME"]).resolve() == root / "test.sqlite3"
        call_command("migrate", interactive=False, verbosity=0)
        call_command("bootstrap", profiles_only=True, verbosity=0)
        profile = Profile.objects.get(slug="universal")
        client = Client.objects.create(name="Comercio ficticio", permissions=["search"])
        client.profiles.add(profile)
        source = Source.objects.create(name="Fuente sintética", kind="searxng",
            base_url="https://search.example.invalid", enabled=True, terms_accepted=True)
        client.sources.add(source)
        search = Search.objects.create(client=client, profile=profile, kind="images",
            state="completed", query={}, fingerprint="gallery-smoke")
        candidate = Candidate.objects.create(search=search, source=source, title="Producto",
            image_url="https://catalog.example.invalid/photo.png")
        path = "/api/v1/candidates/" + candidate.id + "/preview"
        _, token = issue_key(client, "Sintética", ["search"])
        http = HTTP(HTTP_AUTHORIZATION="Bearer " + token)
        other = Client.objects.create(name="Otro ficticio", permissions=["search"])
        _, other_token = issue_key(other, "Sintética", ["search"])
        buf = io.BytesIO()
        Image.new("RGB", (1200, 600), "white").save(buf, "PNG")
        with patch("core.previews.robots_allowed", return_value=0), \
             patch("core.previews.download", return_value=(buf.getvalue(), "image/png", candidate.image_url)) as download:
            assert HTTP().post(path).status_code == 401
            assert HTTP(HTTP_AUTHORIZATION="Bearer " + other_token).post(path).status_code == 404
            assert not download.called
            # The same preview endpoint is used by the browser's operator session.
            operator = get_user_model().objects.create_user("operator-demo", is_staff=True)
            Operator.objects.create(user=operator, client=client)
            browser = HTTP()
            browser.force_login(operator)
            result = browser.post(path, data={}, content_type="application/json")
            assert result.status_code == 200, result.content
            data = result.json()["data"]
            assert (data["width"], data["height"]) == (1200, 600)
            with Image.open(io.BytesIO(base64.b64decode(data["thumbnail_base64"]))) as im:
                assert im.format == "WEBP" and im.size == (384, 192)
            assert download.call_count == 1
            assert not Asset.objects.exists()
            assert not list((root / "library").iterdir())
            # Reset the synthetic cooldown for the independent robots check.
            Source.objects.filter(pk=source.pk).update(last_request_at=None)
            with patch("core.previews.robots_allowed", side_effect=ServiceError("robots_denied", "Denied")):
                assert http.post(path).status_code == 400
            assert download.call_count == 1
            Source.objects.filter(pk=source.pk).update(enabled=False)
            assert http.post(path).status_code == 403
            assert download.call_count == 1
        for title, expected in [
            ("Producto 1000 ml", "preferred"), ("Producto 1 Lt", "preferred"),
            ("Producto x1L", "preferred"), ("Producto 900 cc", "excluded"),
            ("Producto 1 L - 900 cc", "excluded"), ("Producto", "review")
        ]:
            assert classify({"name":"Producto 1 litro"}, {"title":title}, {})["classification"] == expected
        call_command("check", verbosity=0)
        print("GALLERY_SMOKE_OK: synthetic preview, dimensions, tenant isolation, robots, no import, volume ranking.")


if __name__ == "__main__":
    main()
