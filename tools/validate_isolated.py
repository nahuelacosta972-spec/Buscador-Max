#!/usr/bin/env python3
"""Reproduce PostgreSQL, HTTP, browser, restart and restore checks on synthetic data.

Requires test dependencies, Chromium and BM_PG_BIN (directory containing PostgreSQL tools).
Never points at an installed database or service; all data is temporary.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]

def free_port():
    with socket.socket() as sock:
        sock.bind(("localhost", 0))
        return sock.getsockname()[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument("--external", action="store_true", help="Also test a bounded download from the public Books to Scrape sandbox")
    args = parser.parse_args()
    pg_bin = Path(os.environ["BM_PG_BIN"]).resolve()
    with tempfile.TemporaryDirectory(prefix="bm-validation-") as temp:
        directory = Path(temp)
        directory.chmod(0o700)
        pgdata = directory / "postgres"
        pg_port, port = free_port(), free_port()
        log = (directory / "postgres.log").open("w")
        subprocess.run([str(pg_bin / "initdb"), "-D", str(pgdata), "-A", "trust", "-U", "bm_test", "--no-locale", "-E", "UTF8"], stdout=log, stderr=log, check=True)
        # Loopback only, no Unix sockets required by the validation runtime.
        subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(pgdata), "-l", str(directory / "pg-server.log"),
            "-o", f'-h localhost -k "" -p {pg_port} -c shared_buffers=32MB -c max_connections=24', "-w", "start"], stdout=log, stderr=log, check=True)
        process = None
        stub = None
        try:
            import psycopg
            db_uri = f"postgresql://bm_test@localhost:{pg_port}/bm_validation"
            with psycopg.connect(f"postgresql://bm_test@localhost:{pg_port}/postgres", autocommit=True) as db:
                db.execute("CREATE DATABASE bm_validation")
            env = {**os.environ, "BM_TESTING": "1", "BM_SECRET_KEY": secrets.token_urlsafe(48),
                "BM_DATABASE_URL": db_uri, "BM_ALLOWED_HOSTS": "localhost,testserver", "BM_SESSION_HTTPS": "0",
                "BM_REQUIRE_MOUNT": "0", "BM_STATIC_ROOT": str(directory / "static"), "BM_LIBRARY_ROOT": str(directory / "library")}
            # An inherited installation override must never escape this isolated database.
            env.pop("BM_DATABASE_HOST", None)
            Path(env["BM_LIBRARY_ROOT"]).mkdir()
            Path(env["BM_STATIC_ROOT"]).mkdir()
            subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", "--maxfail=3"], cwd=ROOT, env=env, check=True)
            for command in [["migrate", "--noinput"], ["bootstrap", "--profiles-only"], ["collectstatic", "--noinput"]]:
                subprocess.run([sys.executable, "manage.py", *command], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
            os.environ.update(env)
            sys.path.insert(0, str(ROOT))
            os.environ["DJANGO_SETTINGS_MODULE"] = "buscadormax.settings"
            import django
            django.setup()
            from django.contrib.auth import get_user_model
            from core.models import Client, Source, Profile, Product, Operator, Asset
            from core.auth import issue_key, PERMISSIONS
            from core.rules import normalize
            class SearchStub(BaseHTTPRequestHandler):
                def do_GET(self):
                    result = {"results": [{"title": "Champú Marca Demo 1000 ml", "url": "https://catalog.example.invalid/product", "img_src": "https://catalog.example.invalid/photo.png"}], "unresponsive_engines": []}
                    body = json.dumps(result).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                def log_message(self, *args):
                    pass
            stub = ThreadingHTTPServer(("localhost", 0), SearchStub)
            threading.Thread(target=stub.serve_forever, daemon=True).start()
            source = Source.objects.create(name="Motor de prueba sintético", kind="searxng", base_url=f"http://localhost:{stub.server_port}",
                enabled=True, terms_accepted=True, trusted_internal=True, usage_notes="Fixture local aislado", interval_seconds=1)
            customer = Client.objects.create(name="Comercio Demo A", permissions=sorted(PERMISSIONS))
            customer.profiles.set(Profile.objects.all())
            customer.sources.add(source)
            Product.objects.create(client=customer, name="Champú Marca Demo 1000 ml", brand="Marca Demo", normalized=normalize("Champú Marca Demo 1000 ml"), attributes={"volume": "1 litro"})
            operator_client = Client.objects.create(name="Panel interno", permissions=sorted(PERMISSIONS))
            operator_client.profiles.set(Profile.objects.all())
            operator_client.sources.add(source)
            password = secrets.token_urlsafe(24)
            user = get_user_model().objects.create_user("admin-demo", password=password, is_staff=True)
            Operator.objects.create(user=user, client=operator_client)
            # Synthetic image fixture exercises backups and the real library view.
            import io
            import hashlib
            from PIL import Image
            from core.images import normalize_image
            image_buffer = io.BytesIO()
            Image.new("RGB", (320, 240), "#5db5ed").save(image_buffer, "PNG")
            original = image_buffer.getvalue()
            normalized, thumb, width, height = normalize_image(original)
            sha = hashlib.sha256(normalized).hexdigest()
            asset_directory = Path(env["BM_LIBRARY_ROOT"]) / operator_client.id
            asset_directory.mkdir()
            (asset_directory / (sha + ".webp")).write_bytes(normalized)
            (asset_directory / (sha + ".thumb.webp")).write_bytes(thumb)
            Asset.objects.create(client=operator_client, title="Imagen sintética de validación", source_url="https://catalog.example.invalid/photo",
                sha256=sha, original_sha256=hashlib.sha256(original).hexdigest(), size=len(normalized)+len(thumb),
                width=width, height=height, rights="Imagen generada localmente para pruebas", state="pending")
            _, raw = issue_key(customer, "Integración sintética", sorted(PERMISSIONS))
            app_log = (directory / "app.log").open("w")
            def start():
                return subprocess.Popen([sys.executable, "-m", "gunicorn", "buscadormax.wsgi:application", "--bind", f"localhost:{port}",
                    "--workers", "1", "--threads", "2", "--timeout", "120", "--error-logfile", "-"], cwd=ROOT, env=env, stdout=app_log, stderr=app_log)
            import httpx
            base = f"http://localhost:{port}"
            def wait_ready():
                for _ in range(100):
                    try:
                        if httpx.get(base + "/login/", timeout=1, trust_env=False).status_code == 200:
                            return
                    except httpx.HTTPError:
                        pass
                    time.sleep(.1)
                raise RuntimeError("Isolated HTTP server did not become ready")
            process = start()
            wait_ready()
            headers = {"Authorization": "Bearer " + raw}
            assert httpx.get(base + "/api/v1/status", trust_env=False).status_code == 401
            query = {"name": "champú", "profile": "belleza", "brand": "Marca Demo", "attributes": {"volume": "1 l"}}
            result = httpx.post(base + "/api/v1/images/search", json=query, headers=headers, timeout=30, trust_env=False)
            assert result.status_code == 200, result.text
            assert result.json()["data"]["candidates"][0]["classification"] == "preferred"
            assert result.json()["data"]["candidates"][0]["verified"] is False
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("BM_CHROMIUM_PATH"), headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--no-zygote", "--single-process"])
                page = browser.new_page(viewport={"width": 1512, "height": 1000}, device_scale_factor=1,
                                        timezone_id="America/Argentina/Cordoba")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/login/")
                page.get_by_label("Usuario", exact=True).fill("admin-demo")
                page.get_by_label("Contraseña", exact=True).fill(password)
                page.get_by_role("button", name="Ingresar al panel").click()
                page.wait_for_selector(".metric-value")
                for name, heading in [("Clientes", "Clientes"), ("Perfiles", "Perfiles"), ("Fuentes", "Fuentes"), ("Biblioteca", "Biblioteca"), ("Credenciales", "Credenciales"), ("Auditoría", "Auditoría"), ("Límites", "Límites"), ("Configuración", "Configuración")]:
                    page.locator("nav").get_by_role("button", name=name, exact=True).click()
                    page.get_by_text("Cargando información…", exact=True).wait_for(state="hidden")
                    assert page.locator("#page-title").inner_text() == heading
                    assert page.locator("#content .notice.error").count() == 0
                page.locator("nav").get_by_role("button", name="Clientes", exact=True).click()
                page.get_by_role("button", name="Nuevo cliente").click()
                page.get_by_label("Nombre", exact=True).fill("Comercio Demo B")
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector("#editor", state="hidden")
                page.get_by_text("Comercio Demo B", exact=True).wait_for()
                page.locator("nav").get_by_role("button", name="Perfiles", exact=True).click()
                page.get_by_role("button", name="Nuevo perfil").click()
                page.get_by_label("Nombre", exact=True).fill("Perfil Demo")
                page.get_by_label("Identificador", exact=True).fill("perfil-demo")
                page.get_by_role("button", name="Agregar atributo").click()
                page.get_by_label("Identificador del atributo", exact=True).fill("color")
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector("#editor", state="hidden")
                page.get_by_role("heading", name="Perfil Demo", exact=True).wait_for()
                page.locator("nav").get_by_role("button", name="Fuentes", exact=True).click()
                page.get_by_role("button", name="Agregar fuente").click()
                page.get_by_label("Nombre", exact=True).fill("Catálogo Demo deshabilitado")
                page.get_by_label("URL base", exact=True).fill("https://catalog.example.invalid")
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector("#editor", state="hidden")
                page.get_by_text("Catálogo Demo deshabilitado", exact=True).wait_for()
                page.locator("nav").get_by_role("button", name="Credenciales", exact=True).click()
                page.get_by_role("button", name="Generar credencial").click()
                page.locator('select[name="client_id"]').select_option(label="Comercio Demo B")
                page.get_by_label("Etiqueta", exact=True).fill("Clave sintética B")
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector(".key-once")
                assert page.locator(".key-once").inner_text().startswith("bm_")
                page.get_by_role("button", name="Ya la guardé").click()
                row = page.locator("tr").filter(has_text="Clave sintética B")
                row.get_by_role("button", name="Rotar", exact=True).click()
                page.get_by_role("button", name="Confirmar", exact=True).click()
                page.wait_for_selector(".key-once")
                page.get_by_role("button", name="Ya la guardé").click()
                page.locator("tr").filter(has_text="Clave sintética B").get_by_role("button", name="Revocar", exact=True).click()
                page.get_by_role("button", name="Confirmar", exact=True).click()
                page.locator("nav").get_by_role("button", name="Biblioteca", exact=True).click()
                page.get_by_role("button", name="Revisar", exact=True).click()
                page.locator('select[name="state"]').select_option("approved")
                page.get_by_label("Verifiqué visualmente producto y variante", exact=True).check()
                page.get_by_label("Verifiqué los derechos de utilización", exact=True).check()
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector("#editor", state="hidden")
                page.get_by_text("Aprobada", exact=True).wait_for()
                page.get_by_role("button", name="Compartir", exact=True).click()
                page.get_by_label("Comercio Demo B", exact=True).check()
                page.get_by_role("button", name="Guardar cambios").click()
                page.wait_for_selector("#editor", state="hidden")
                page.locator("nav").get_by_role("button", name="Buscador de prueba", exact=True).click()
                page.get_by_label("Producto", exact=True).fill("Champú")
                page.locator(".search-advanced summary").click()
                page.get_by_label("Marca · opcional", exact=True).fill("Marca Demo")
                page.locator("#search-profile").select_option("belleza")
                page.get_by_label("Volumen · opcional", exact=True).fill("1000 ml")
                page.locator('select[name="kind"]').select_option("images")
                # No real external downloads from the browser validation fixture.
                import base64
                thumbnail = base64.b64encode(thumb).decode("ascii")
                # Install the response before submitting the search.
                page.route("**/api/v1/candidates/*/preview",
                    lambda route: route.fulfill(json={"data": {"width": 1200, "height": 900,
                        "thumbnail_base64": thumbnail}, "meta": {}}))
                page.locator("#test-search").get_by_role("button", name="Buscar", exact=True).click()
                page.wait_for_selector("#gallery-match .candidate-card img")
                assert "Preferente" in page.locator("#search-results").inner_text()
                assert "1200 × 900 px" in page.locator("#gallery-match").inner_text()
                page.locator("#gallery-mode").select_option("low")
                assert page.locator("#gallery-match .candidate-card:visible").count() == 0
                page.locator("#gallery-mode").select_option("all")
                assert page.locator("#gallery-match .candidate-card:visible").count() == 1
                page.locator("#gallery-match .candidate-zoom").click()
                page.wait_for_selector("dialog[open] .review-image")
                page.keyboard.press("Escape")
                page.unroute("**/api/v1/candidates/*/preview")
                page.locator("nav").get_by_role("button", name="Resumen", exact=True).click()
                page.wait_for_selector(".metric-value")
                page.locator("#toast").wait_for(state="hidden")
                if args.screenshots:
                    target = ROOT / "docs/images"
                    target.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(target / "panel-desktop.png"), full_page=True, animations="disabled")
                for width in [390, 360, 768]:
                    page.set_viewport_size({"width": width, "height": 844})
                    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth"), "Horizontal overflow"
                    if width == 390 and args.screenshots:
                        page.screenshot(path=str(ROOT / "docs/images/panel-mobile.png"), full_page=True, animations="disabled")
                    page.get_by_role("button", name="Abrir navegación").click()
                    page.locator("nav").get_by_role("button", name="Buscador de prueba", exact=True).click()
                    page.wait_for_selector("#test-search")
                    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
                    page.get_by_role("button", name="Abrir navegación").click()
                    page.locator("nav").get_by_role("button", name="Resumen", exact=True).click()
                    page.wait_for_selector(".metric-value")
                assert not errors, errors
                browser.close()
            process.terminate()
            process.wait(timeout=20)
            process = start()
            wait_ready()
            assert httpx.get(base + "/api/v1/status", headers=headers, trust_env=False).status_code == 200
            process.terminate()
            process.wait(timeout=20)
            process = None
            # Real pg_dump -> new database -> pg_restore; never restores over the candidate.
            backup_env = {**env, "PATH": str(pg_bin) + os.pathsep + os.environ["PATH"]}
            config = directory / "service.env"
            config.write_text("\n".join(k+"="+v for k,v in env.items() if k.startswith("BM_")) + "\n")
            config.chmod(0o600)
            backup = directory / "backup"
            subprocess.run([sys.executable, str(ROOT / "tools/backup.py"), "--env-file", str(config), "--output", str(backup)], env=backup_env, check=True)
            with psycopg.connect(f"postgresql://bm_test@localhost:{pg_port}/postgres", autocommit=True) as db:
                db.execute("CREATE DATABASE bm_restore")
            restore_uri = f"postgresql://bm_test@localhost:{pg_port}/bm_restore"
            restore_config = directory / "restore.env"
            restored_library = directory / "restored-library"
            restored_library.mkdir()
            restore_values = {**env, "BM_DATABASE_URL": restore_uri, "BM_LIBRARY_ROOT": str(restored_library)}
            restore_config.write_text("\n".join(k+"="+v for k,v in restore_values.items() if k.startswith("BM_")) + "\n")
            restore_config.chmod(0o600)
            subprocess.run([sys.executable, str(ROOT / "tools/restore_empty.py"), "--env-file", str(restore_config), "--backup", str(backup)], env=backup_env, check=True)
            assert (restored_library / operator_client.id / (sha + ".webp")).read_bytes() == normalized
            from psycopg import sql
            with psycopg.connect(db_uri) as original, psycopg.connect(restore_uri) as restored:
                tables = original.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()
                for (table,) in tables:
                    statement = sql.SQL("SELECT count(*) FROM {} ").format(sql.Identifier(table))
                    assert original.execute(statement).fetchone() == restored.execute(statement).fetchone()
            external = "not_requested"
            if args.external:
                from core.security import download
                from core.images import normalize_image
                from scrapy.http import HtmlResponse
                url = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
                body, _, _ = download(url, max_bytes=500_000)
                response = HtmlResponse(url=url, body=body, encoding="utf-8")
                photo = response.urljoin(response.css(".item.active img::attr(src)").get())
                image, _, _ = download(photo, max_bytes=2_000_000)
                _, _, width, height = normalize_image(image)
                assert width > 16 and height > 16
                external = "passed"
            print(json.dumps({"postgres_tests": "passed", "http_auth_and_search": "passed", "browser_desktop_and_mobile": "passed",
                "controlled_restart": "passed", "database_dump_restore_row_counts": "passed", "external_sandbox_download": external}))
        finally:
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=20)
            if stub:
                stub.shutdown()
                stub.server_close()
            subprocess.run([str(pg_bin / "pg_ctl"), "-D", str(pgdata), "-m", "fast", "-w", "stop"], stdout=log, stderr=log, check=False)
            log.close()

if __name__ == "__main__":
    main()
