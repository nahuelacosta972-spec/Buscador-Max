import os
os.environ.setdefault("BM_TESTING", "1")
os.environ.setdefault("BM_SESSION_HTTPS", "0")
os.environ.setdefault("BM_ALLOWED_HOSTS", "testserver,localhost")

import pytest
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import Client as HttpClient
from core.models import Client, Profile, Operator
from core.auth import issue_key, PERMISSIONS

@pytest.fixture
def tenant(db):
    call_command("bootstrap", profiles_only=True, verbosity=0)
    c = Client.objects.create(name="Comercio de prueba", permissions=sorted(PERMISSIONS))
    c.profiles.set(Profile.objects.all())
    return c

@pytest.fixture
def other(tenant):
    c = Client.objects.create(name="Otro comercio ficticio", permissions=sorted(PERMISSIONS))
    c.profiles.set(Profile.objects.all())
    return c

@pytest.fixture
def token(tenant):
    return issue_key(tenant, "Prueba sintética", sorted(PERMISSIONS))

@pytest.fixture
def http(token):
    return HttpClient(HTTP_AUTHORIZATION="Bearer " + token[1])

@pytest.fixture
def admin(tenant):
    user = get_user_model().objects.create_user("operador", password="synthetic-long-passphrase", is_staff=True)
    Operator.objects.create(user=user, client=tenant)
    client = HttpClient()
    client.force_login(user)
    return client

@pytest.fixture
def library(tmp_path, settings):
    root = tmp_path / "library"
    root.mkdir()
    settings.BM_LIBRARY_ROOT = root
    settings.BM_REQUIRE_MOUNT = False
    settings.BM_DISK_RESERVE = 0
    return root
