"""Installation values come exclusively from the process environment."""
import os
from pathlib import Path
from urllib.parse import urlsplit, unquote
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
TESTING = os.environ.get("BM_TESTING") == "1"
SECRET_KEY = os.environ.get("BM_SECRET_KEY", "")
if not SECRET_KEY:
    if not TESTING:
        raise ImproperlyConfigured("Configure BM_SECRET_KEY outside the source tree")
    SECRET_KEY = "synthetic-test-key-only-never-install"
if not TESTING and (len(SECRET_KEY) < 40 or SECRET_KEY.startswith("REPLACE_")):
    raise ImproperlyConfigured("BM_SECRET_KEY must be a locally generated random secret of at least 40 characters")
DEBUG = False
ALLOWED_HOSTS = os.environ.get("BM_ALLOWED_HOSTS", "localhost").split(",")
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware", "core.middleware.SecurityHeaders",
]
ROOT_URLCONF = "buscadormax.urls"
WSGI_APPLICATION = "buscadormax.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages"]}}]
db = urlsplit(os.environ.get("BM_DATABASE_URL", "sqlite:///" + str(BASE_DIR / "data" / "development.sqlite3")))
if db.scheme == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": unquote(db.path),
                             "OPTIONS": {"timeout": 30}}}
elif db.scheme in {"postgresql", "postgres"}:
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": unquote(db.path.lstrip("/")),
        "USER": unquote(db.username or ""), "PASSWORD": unquote(db.password or ""), "HOST": os.environ.get("BM_DATABASE_HOST", db.hostname or ""),
        "PORT": db.port or "", "CONN_MAX_AGE": 0, "OPTIONS": {"connect_timeout": 5}}}
else:
    raise ImproperlyConfigured("Unsupported BM_DATABASE_URL")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "es-ar"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = Path(os.environ.get("BM_STATIC_ROOT", BASE_DIR / "data" / "static"))
BM_LIBRARY_ROOT = Path(os.environ.get("BM_LIBRARY_ROOT", BASE_DIR / "data" / "library"))
_library, _static = BM_LIBRARY_ROOT.resolve(), STATIC_ROOT.resolve()
if _library == _static or _library in _static.parents or _static in _library.parents:
    raise ImproperlyConfigured("Library and public static directories must be separate")
BM_REQUIRE_MOUNT = os.environ.get("BM_REQUIRE_MOUNT", "1") == "1"
BM_LIBRARY_LIMIT = int(os.environ.get("BM_LIBRARY_LIMIT", 30 * 1024**3))
BM_DISK_RESERVE = int(os.environ.get("BM_DISK_RESERVE", 1024**3))
BM_DOWNLOAD_BYTES = int(os.environ.get("BM_DOWNLOAD_BYTES", 8 * 1024**2))
BM_MAX_PIXELS = int(os.environ.get("BM_MAX_PIXELS", 16_000_000))
BM_CONCURRENCY = int(os.environ.get("BM_CONCURRENCY", "2"))
BM_TIMEOUT = int(os.environ.get("BM_TIMEOUT", "12"))
BM_CACHE_SECONDS = int(os.environ.get("BM_CACHE_SECONDS", "300"))
BM_IMAGE_QUALITY = int(os.environ.get("BM_IMAGE_QUALITY", "85"))
BM_SESSION_HTTPS = os.environ.get("BM_SESSION_HTTPS", "1") == "1"
SESSION_COOKIE_SECURE = BM_SESSION_HTTPS
CSRF_COOKIE_SECURE = BM_SESSION_HTTPS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_AGE = 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_TRUSTED_ORIGINS = [x for x in os.environ.get("BM_CSRF_TRUSTED_ORIGINS", "").split(",") if x]
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"
