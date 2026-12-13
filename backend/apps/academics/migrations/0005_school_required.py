"""Step 3 of 3: every row has a school now (tenancy 0002), so make the column required."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("academics", "0004_school_nullable"),
        ("tenancy", "0002_backfill_demo_school"),
    ]

    operations = [
        migrations.AlterField(
            model_name="grade",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="subject",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="schoolclass",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="lesson",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="exam",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="assignment",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="result",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        migrations.AlterField(
            model_name="attendance",
            name="school",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="tenancy.school",
            ),
        ),
        # Uniqueness becomes per school: the old global unique=True goes, a constraint replaces it.
        migrations.AlterField(
            model_name="grade", name="level", field=models.PositiveSmallIntegerField()
        ),
        migrations.AlterField(
            model_name="subject", name="name", field=models.CharField(max_length=100)
        ),
        migrations.AlterField(
            model_name="schoolclass", name="name", field=models.CharField(max_length=50)
        ),
        migrations.AddConstraint(
            model_name="grade",
            constraint=models.UniqueConstraint(
                fields=("school", "level"), name="grade_unique_level_per_school"
            ),
        ),
        migrations.AddConstraint(
            model_name="subject",
            constraint=models.UniqueConstraint(
                fields=("school", "name"), name="subject_unique_name_per_school"
            ),
        ),
        migrations.AddConstraint(
            model_name="schoolclass",
            constraint=models.UniqueConstraint(
                fields=("school", "name"), name="class_unique_name_per_school"
            ),
        ),
    ]
