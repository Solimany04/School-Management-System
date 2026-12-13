"""Step 3 of 3: every row has a school now (tenancy 0002), so make the column required."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("communication", "0002_school_nullable"),
        ("tenancy", "0002_backfill_demo_school"),
    ]

    operations = [
        migrations.AlterField(
            model_name="event",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="announcement",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
    ]
