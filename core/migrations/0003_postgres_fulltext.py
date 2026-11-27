from django.db import migrations

def forward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("CREATE INDEX core_product_fulltext ON core_product USING GIN (to_tsvector('simple', COALESCE(normalized, '')))")

def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP INDEX IF EXISTS core_product_fulltext")

class Migration(migrations.Migration):
    dependencies = [("core", "0002_product_updated_at")]
    operations = [migrations.RunPython(forward, backward)]
