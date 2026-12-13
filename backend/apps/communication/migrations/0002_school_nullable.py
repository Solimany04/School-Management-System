"""Step 1 of 3: add `school` as nullable. tenancy 0002 fills it, step 3 makes it required."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("communication", "0001_initial"),
        ("tenancy", "0001_school_and_settings"),
    ]

    operations = [
        migrations.AddField(
            model_name="event",
            name="school",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AddField(
            model_name="announcement",
            name="school",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
    ]
