from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("leads", "0002_synthetic_origin")]

    operations = [
        migrations.AddField(
            model_name="lead",
            name="confirmation_requested_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="confirmación solicitada el"
            ),
        ),
    ]
