from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from core.models import Batch, Client, Credential, Gate
from core.auth import Principal, audit
from core.search import perform_search
from core.errors import ServiceError

class Command(BaseCommand):
    help = "Process bounded batches once; safe to run from a dedicated timer."

    def add_arguments(self, parser):
        parser.add_argument("--max-jobs", type=int, default=1)

    def handle(self, *args, **options):
        for _ in range(min(max(options["max_jobs"], 1), 10)):
            now = timezone.now()
            with transaction.atomic():
                Gate.objects.select_for_update().get(pk=1)
                job = Batch.objects.filter(state="pending").order_by("created_at").first()
                if not job:
                    job = Batch.objects.filter(state="running", claimed_until__lt=now).order_by("created_at").first()
                if not job:
                    return
                job = Batch.objects.select_for_update().get(pk=job.pk)
                job.state, job.claimed_until = "running", now + timedelta(hours=1)
                job.save(update_fields=["state", "claimed_until"])
            results = job.results
            try:
                for query in job.requests["searches"][len(results):]:
                    client = Client.objects.get(pk=job.client_id)
                    key = Credential.objects.get(pk=job.credential_id) if job.credential_id else None
                    if not client.active or (key and key.revoked_at):
                        raise ServiceError("authorization_changed", "Autorización revocada", 403)
                    permissions = set(job.permissions) & set(client.permissions)
                    if key:
                        permissions &= set(key.permissions)
                    if not {"batch", "search"}.issubset(permissions):
                        raise ServiceError("authorization_changed", "Permisos modificados", 403)
                    principal = Principal(client, permissions, "batch:" + job.id, key)
                    result = perform_search(principal, query, job.requests["kind"])
                    results.append({"search_id": result["id"]})
                    job.results = results
                    job.save(update_fields=["results"])
                job.state, job.error_code = "completed", ""
            except ServiceError as exc:
                job.error_code = exc.code
                job.state = "pending" if exc.status == 429 else "failed"
            except Exception:
                job.error_code, job.state = "internal_error", "failed"
            job.save(update_fields=["state", "error_code"])
            self.stdout.write("Batch processed: " + job.state)
