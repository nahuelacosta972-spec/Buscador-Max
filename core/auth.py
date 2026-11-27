import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from contextlib import contextmanager
from django.db import transaction
from django.utils import timezone
from ninja.security import HttpBearer, SessionAuth
from .models import Credential, Client, Gate, Lease, Audit, Operator
from .errors import ServiceError
from django.conf import settings

PERMISSIONS = {"search", "library", "import", "approve", "batch", "deliver"}

@dataclass
class Principal:
    client: Client
    permissions: set
    actor: str
    credential: Credential | None = None
    admin: bool = False

def audit(principal, action, object_id=""):
    Audit.objects.create(client=principal.client, actor=principal.actor, action=action, object_id=object_id)

def issue_key(client, label, permissions):
    if not set(permissions).issubset(PERMISSIONS) or not set(permissions).issubset(client.permissions):
        raise ServiceError("invalid_permissions", "Permisos no autorizados para este cliente")
    raw = "bm_" + secrets.token_urlsafe(36)
    key = Credential.objects.create(client=client, label=label, prefix=raw[:12],
        verifier=hashlib.sha256(raw.encode()).hexdigest(), permissions=permissions)
    return key, raw

class TokenAuth(HttpBearer):
    def authenticate(self, request, token):
        if len(token) > 256:
            return None
        verifier = hashlib.sha256(token.encode()).hexdigest()
        key = Credential.objects.select_related("client").filter(verifier=verifier, revoked_at=None, client__active=True).first()
        if key and hmac.compare_digest(key.verifier, verifier):
            return Principal(key.client, set(key.permissions) & set(key.client.permissions), "key:" + key.id, key)
        return None

class PanelAuth(SessionAuth):
    def __call__(self, request):
        if request.headers.get("Authorization") or not request.user.is_authenticated:
            return None
        return super().__call__(request)

    def authenticate(self, request, key=None):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_staff:
            return None
        operator = Operator.objects.select_related("client").filter(user=request.user, client__active=True).first()
        if not operator:
            return None
        return Principal(operator.client, set(operator.client.permissions), "user:" + str(request.user.pk), admin=True)

def require(request, permission=None, admin=False):
    principal = request.auth
    if not principal or (admin and not principal.admin) or (permission and permission not in principal.permissions):
        raise ServiceError("forbidden", "No tiene permiso para esta operación", 403)
    # Recheck mutable authorization at the point of use, including queued operations.
    principal.client.refresh_from_db()
    if not principal.client.active:
        raise ServiceError("client_suspended", "Cliente suspendido", 403)
    if principal.credential and Credential.objects.filter(pk=principal.credential.pk, revoked_at__isnull=False).exists():
        raise ServiceError("credential_revoked", "Credencial revocada", 401)
    return principal

def charge(client):
    now = timezone.now()
    with transaction.atomic():
        obj = Client.objects.select_for_update().get(pk=client.pk)
        # UPDATE also takes a write lock on SQLite, PostgreSQL already has the row lock.
        Client.objects.filter(pk=obj.pk).update(active=obj.active)
        obj.refresh_from_db()
        if not obj.active:
            raise ServiceError("client_suspended", "Cliente suspendido", 403)
        if not obj.minute_start or now - obj.minute_start >= timedelta(minutes=1):
            obj.minute_start, obj.minute_count = now, 0
        if obj.day != now.date():
            obj.day, obj.day_count = now.date(), 0
        if obj.minute_count >= obj.per_minute or obj.day_count >= obj.per_day:
            raise ServiceError("rate_limit", "Límite de consultas alcanzado", 429)
        obj.minute_count += 1
        obj.day_count += 1
        obj.save(update_fields=["minute_start", "minute_count", "day", "day_count"])

@contextmanager
def search_slot(client):
    now = timezone.now()
    with transaction.atomic():
        Gate.objects.get_or_create(pk=1)
        gate = Gate.objects.select_for_update().get(pk=1)
        Gate.objects.filter(pk=gate.pk).update(id=1)
        Lease.objects.filter(expires_at__lte=now).delete()
        if Lease.objects.count() >= settings.BM_CONCURRENCY or Lease.objects.filter(client=client).count() >= client.max_concurrent:
            raise ServiceError("busy", "Buscador ocupado; reintente más tarde", 429)
        # One bounded request may consult multiple sources (max 4); lease survives worker failure.
        lease = Lease.objects.create(client=client, expires_at=now + timedelta(seconds=settings.BM_TIMEOUT * 8 + 60))
    try:
        yield
    finally:
        Lease.objects.filter(pk=lease.pk).delete()
