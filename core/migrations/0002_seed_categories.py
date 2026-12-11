from django.db import migrations

from core.categories import CATEGORIES


def seed(apps, schema_editor):
    Category = apps.get_model("core", "Category")
    for order, (key, label, icon, color) in enumerate(CATEGORIES, start=1):
        Category.objects.update_or_create(
            key=key,
            defaults={"label": label, "sort_order": order, "is_active": True,
                      "ui_meta": {"icon": icon, "color": color}},
        )


def unseed(apps, schema_editor):
    apps.get_model("core", "Category").objects.filter(key__in=[c[0] for c in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
