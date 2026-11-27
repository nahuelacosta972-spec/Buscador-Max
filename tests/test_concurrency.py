import pytest
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from core.auth import search_slot
from core.models import Lease
from core.errors import ServiceError

pytestmark = pytest.mark.django_db

def test_per_client_and_global_concurrency(tenant, other, settings):
    settings.BM_CONCURRENCY = 2
    with search_slot(tenant):
        with pytest.raises(ServiceError) as error:
            with search_slot(tenant):
                pass
        assert error.value.code == "busy"
        with search_slot(other):
            with pytest.raises(ServiceError):
                with search_slot(other):
                    pass
    assert Lease.objects.count() == 0

def test_expired_lease_and_error_release(tenant):
    Lease.objects.create(client=tenant, expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(RuntimeError):
        with search_slot(tenant):
            assert Lease.objects.count() == 1
            raise RuntimeError("Injected failure")
    assert Lease.objects.count() == 0
