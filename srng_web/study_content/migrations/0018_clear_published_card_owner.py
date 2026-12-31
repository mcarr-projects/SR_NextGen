from django.db import migrations
from django.db.models import F


def clear_owner(apps, schema_editor):
    """Published cards belong to nobody. Their author stays recorded."""
    Card = apps.get_model("study_content", "Card")
    Card.objects.filter(visibility="published").update(owner=None)


def restore_owner(apps, schema_editor):
    """Give each card without an owner back to its author."""
    Card = apps.get_model("study_content", "Card")
    Card.objects.filter(owner=None).update(owner=F("author"))


class Migration(migrations.Migration):

    dependencies = [
        ("study_content", "0017_card_owner_optional"),
    ]

    operations = [
        migrations.RunPython(clear_owner, restore_owner),
    ]
