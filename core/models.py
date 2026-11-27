import uuid
from django.db import models
from django.conf import settings

def uid():
    return uuid.uuid4().hex

class Profile(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=300, blank=True)
    rules = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

class Source(models.Model):
    KINDS = [("searxng", "SearXNG"), ("catalog", "Catálogo autorizado")]
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20, choices=KINDS)
    base_url = models.URLField(max_length=1000)
    enabled = models.BooleanField(default=False)
    terms_accepted = models.BooleanField(default=False)
    usage_notes = models.CharField(max_length=500, blank=True)
    import_allowed = models.BooleanField(default=False)
    interval_seconds = models.PositiveIntegerField(default=2)
    last_request_at = models.DateTimeField(null=True)
    last_checked_at = models.DateTimeField(null=True)
    state = models.CharField(max_length=20, default="unchecked")
    error_code = models.CharField(max_length=80, blank=True)
    # Private installations may explicitly configure the existing local metasearch engine.
    # This exception is NEVER used for catalog or image URLs.
    trusted_internal = models.BooleanField(default=False)

class Client(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    name = models.CharField(max_length=120)
    active = models.BooleanField(default=True)
    profiles = models.ManyToManyField(Profile)
    sources = models.ManyToManyField(Source, blank=True)
    permissions = models.JSONField(default=list)
    per_minute = models.PositiveIntegerField(default=30)
    per_day = models.PositiveIntegerField(default=1000)
    storage_limit = models.PositiveBigIntegerField(default=1024**3)
    max_concurrent = models.PositiveIntegerField(default=1)
    minute_start = models.DateTimeField(null=True)
    minute_count = models.PositiveIntegerField(default=0)
    day = models.DateField(null=True)
    day_count = models.PositiveIntegerField(default=0)
    configuration = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

class Credential(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    label = models.CharField(max_length=100)
    prefix = models.CharField(max_length=24, db_index=True)
    verifier = models.CharField(max_length=64, unique=True)
    permissions = models.JSONField(default=list)
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Operator(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    client = models.OneToOneField(Client, on_delete=models.PROTECT)

class Product(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, null=True)
    name = models.CharField(max_length=500)
    normalized = models.TextField(db_index=True)
    brand = models.CharField(max_length=120, blank=True)
    attributes = models.JSONField(default=dict)
    url = models.URLField(max_length=2000, blank=True)
    image_url = models.URLField(max_length=2000, blank=True)
    manufacturer_code = models.CharField(max_length=100, blank=True)
    barcode = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class Search(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    profile = models.ForeignKey(Profile, on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)
    state = models.CharField(max_length=20, default="running")
    query = models.JSONField()
    fingerprint = models.CharField(max_length=64, db_index=True)
    degraded = models.BooleanField(default=False)
    cache_hit = models.BooleanField(default=False)
    source_states = models.JSONField(default=list)
    elapsed_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

class Candidate(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    search = models.ForeignKey(Search, related_name="candidates", on_delete=models.CASCADE)
    source = models.ForeignKey(Source, null=True, on_delete=models.PROTECT)
    title = models.CharField(max_length=500)
    url = models.URLField(max_length=2000, blank=True)
    image_url = models.URLField(max_length=2000, blank=True)
    thumbnail_ref = models.TextField(blank=True, default="")
    attributes = models.JSONField(default=dict)
    score = models.FloatField(default=0)
    classification = models.CharField(max_length=20, default="review")
    reasons = models.JSONField(default=list)

class Asset(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    candidate = models.ForeignKey(Candidate, null=True, on_delete=models.PROTECT)
    shared_with = models.ManyToManyField(Client, related_name="shared_assets", blank=True)
    title = models.CharField(max_length=500)
    source_url = models.URLField(max_length=2000)
    sha256 = models.CharField(max_length=64)
    original_sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    rights = models.CharField(max_length=500)
    state = models.CharField(max_length=20, default="pending")
    reviewed_by = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["client", "original_sha256"], name="tenant_original_hash")]

class Audit(models.Model):
    client = models.ForeignKey(Client, null=True, on_delete=models.PROTECT)
    actor = models.CharField(max_length=100)
    action = models.CharField(max_length=80)
    object_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

class Gate(models.Model):
    id = models.PositiveIntegerField(primary_key=True, default=1)

class Lease(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    expires_at = models.DateTimeField(db_index=True)

class Batch(models.Model):
    id = models.CharField(primary_key=True, max_length=32, default=uid, editable=False)
    client = models.ForeignKey(Client, on_delete=models.PROTECT)
    requests = models.JSONField()
    results = models.JSONField(default=list)
    state = models.CharField(max_length=20, default="pending")
    error_code = models.CharField(max_length=80, blank=True)
    permissions = models.JSONField(default=list)
    credential = models.ForeignKey(Credential, null=True, on_delete=models.PROTECT)
    claimed_until = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

class LoginAttempt(models.Model):
    digest = models.CharField(max_length=64, unique=True)
    count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField()
