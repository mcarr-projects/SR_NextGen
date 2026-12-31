from django.db import migrations
from django.db.models import F


def fill_author(apps, schema_editor):
    """Until now only a deck's owner was recorded, so they become its author."""
    Deck = apps.get_model("study_content", "Deck")
    Deck.objects.filter(author=None).update(author=F("owner"))


class Migration(migrations.Migration):

    dependencies = [
        ("study_content", "0014_deck_author"),
    ]

    operations = [
        migrations.RunPython(fill_author, migrations.RunPython.noop),
    ]
