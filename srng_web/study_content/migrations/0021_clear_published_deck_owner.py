from django.db import migrations
from django.db.models import Count, F
from django.db.models.functions import Lower


def clear_owner(apps, schema_editor):
    """Published decks belong to nobody. Their author stays recorded.

    Names were unique per owner, so published decks can share one. The next
    migration refuses that. Stop here instead, naming the decks to rename.
    """
    published = apps.get_model("study_content", "Deck").objects.filter(
        visibility="published",
    )
    names = (
        published.annotate(key=Lower("name")).values("key")
        .annotate(decks=Count("pk")).filter(decks__gt=1)
        .order_by("key").values_list("key", flat=True)
    )
    if names:
        raise ValueError(
            "Rename published decks that share a name, ignoring case, then "
            f"migrate again: {', '.join(names)}"
        )
    published.update(owner=None)


def restore_owner(apps, schema_editor):
    """Give each deck without an owner back to its author."""
    Deck = apps.get_model("study_content", "Deck")
    Deck.objects.filter(owner=None).update(owner=F("author"))


class Migration(migrations.Migration):

    dependencies = [
        ("study_content", "0020_deck_owner_optional"),
    ]

    operations = [
        migrations.RunPython(clear_owner, restore_owner),
    ]
