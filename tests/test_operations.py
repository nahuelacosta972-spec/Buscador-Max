import importlib.util
from pathlib import Path
import pytest
from django.core.management import call_command, CommandError
from django.db import connection

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prepare_release", ROOT / "tools/prepare_release.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def test_configuration_is_literal_not_shell(tmp_path):
    config = tmp_path / "config.env"
    config.write_text("BM_SECRET_KEY=$(never-execute-this)\n")
    config.chmod(0o600)
    assert module.read_environment(config)["BM_SECRET_KEY"] == "$(never-execute-this)"

def test_configuration_rejects_shared_permissions_and_nonservice_variables(tmp_path):
    config = tmp_path / "config.env"
    config.write_text("BM_SECRET_KEY=synthetic\n")
    config.chmod(0o644)
    with pytest.raises(ValueError):
        module.read_environment(config)
    config.chmod(0o600)
    config.write_text("PATH=unsafe\n")
    with pytest.raises(ValueError):
        module.read_environment(config)

@pytest.mark.django_db(transaction=True)
def test_preflight_refuses_unrelated_tables(tenant, library, settings):
    settings.SECRET_KEY = "synthetic-local-test-value-only-" * 3
    call_command("preflight", allow_sqlite=True)
    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE unrelated_prototype (id integer)")
    try:
        with pytest.raises(CommandError, match="Unrelated tables"):
            call_command("preflight", allow_sqlite=True)
        assert "unrelated_prototype" in connection.introspection.table_names()
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE unrelated_prototype")
