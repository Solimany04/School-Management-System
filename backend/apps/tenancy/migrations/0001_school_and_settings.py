import apps.tenancy.models
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="School",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("slug", models.SlugField(unique=True)),
                ("name", models.JSONField(default=dict)),
                (
                    "status",
                    models.CharField(
                        choices=[("onboarding", "Onboarding"), ("active", "Active"), ("suspended", "Suspended")],
                        default="active",
                        max_length=10,
                    ),
                ),
                ("timezone", models.CharField(default="Africa/Cairo", max_length=64)),
                ("contract_start", models.DateField(blank=True, null=True)),
                ("contract_end", models.DateField(blank=True, null=True)),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="SchoolSettings",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "school",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="settings",
                        serialize=False,
                        to="tenancy.school",
                    ),
                ),
                ("enabled_languages", models.JSONField(default=apps.tenancy.models.default_languages)),
                ("default_language", models.CharField(default="en", max_length=8)),
                ("contract_branding", models.JSONField(blank=True, default=dict)),
                ("current_branding", models.JSONField(blank=True, default=dict)),
            ],
            options={"verbose_name_plural": "school settings"},
        ),
    ]
