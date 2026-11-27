from concurrent.futures import ThreadPoolExecutor
import threading
import pytest
from django.db import connection, connections
from core.auth import charge, search_slot
from core.models import Client
from core.errors import ServiceError

pytestmark = pytest.mark.django_db(transaction=True)

def postgres_only():
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL for real row-lock concurrency")

def test_parallel_requests_cannot_exceed_quota(tenant):
    postgres_only()
    tenant.per_minute = 5
    tenant.save()
    barrier = threading.Barrier(8)
    def run(_):
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            try:
                charge(Client.objects.get(pk=tenant.pk))
                return "allowed"
            except ServiceError as exc:
                return exc.code
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=8) as pool:
        result = list(pool.map(run, range(8)))
    assert result.count("allowed") == 5
    assert result.count("rate_limit") == 3
    assert Client.objects.get(pk=tenant.pk).minute_count == 5

def test_global_lease_shared_across_workers(tenant, other, settings):
    postgres_only()
    settings.BM_CONCURRENCY = 1
    def attempt():
        connections.close_all()
        try:
            with search_slot(Client.objects.get(pk=other.pk)):
                return "allowed"
        except ServiceError as exc:
            return exc.code
        finally:
            connections.close_all()
    with search_slot(tenant):
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(attempt).result(timeout=10) == "busy"

def test_fulltext_index_exists(tenant):
    postgres_only()
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'core_product'")
        assert "core_product_fulltext" in {row[0] for row in cursor.fetchall()}
