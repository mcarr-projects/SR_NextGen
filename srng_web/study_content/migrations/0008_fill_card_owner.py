from django.db import migrations
from django.db.models import F


def fill_owner(apps, schema_editor):
    """Until now a card's author also controlled it, so they become its owner."""
    Card = apps.get_model("study_content", "Card")
    Card.objects.filter(owner=None).update(owner=F("author"))


class Migration(migrations.Migration):

    dependencies = [
        ("study_content", "0007_card_owner"),
    ]

    operations = [
        migrations.RunPython(fill_owner, migrations.RunPython.noop),
    ]
