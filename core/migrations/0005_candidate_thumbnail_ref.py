from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0004_search_state")]
    operations = [migrations.AddField(model_name="candidate", name="thumbnail_ref", field=models.TextField(blank=True, default=""))]
