"""Drop User.role: a person's role now lives in their memberships (tenancy 0004 copied it)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_user_is_platform_admin"),
        # The memberships must be created from `role` BEFORE the column disappears.
        ("tenancy", "0004_backfill_memberships"),
    ]

    operations = [
        # Going backwards re-adds the column; a NOT NULL column needs a value for existing rows,
        # so first allow an empty one (tenancy 0004's reverse then fills it from the memberships).
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(blank=True, default="", max_length=10),
        ),
        migrations.RemoveField(model_name="user", name="role"),
    ]
