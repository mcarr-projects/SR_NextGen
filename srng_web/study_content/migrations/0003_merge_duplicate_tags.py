from django.db import migrations


def _normalize(name):
    # Frozen copy of study_content.models.normalize_tag_name, so later changes
    # to that function don't change what this migration does.
    return " ".join(word[:1].upper() + word[1:] for word in name.split())


def merge_duplicate_tags(apps, schema_editor):
    """Normalize tag names and merge tags that differ only by case or spacing.

    The oldest tag in each group survives. Cards on the other tags move to it,
    then the other tags are deleted.
    """
    Tag = apps.get_model("study_content", "Tag")
    CardTag = apps.get_model("study_content", "Card").tags.through

    groups = {}
    for tag in Tag.objects.order_by("id"):
        groups.setdefault(_normalize(tag.name).casefold(), []).append(tag)

    for tags in groups.values():
        survivor, duplicates = tags[0], tags[1:]
        for duplicate in duplicates:
            already_tagged = CardTag.objects.filter(tag=survivor).values("card_id")
            CardTag.objects.filter(tag=duplicate, card_id__in=already_tagged).delete()
            CardTag.objects.filter(tag=duplicate).update(tag=survivor)
            duplicate.delete()

        normalized = _normalize(survivor.name)
        if survivor.name != normalized:
            Tag.objects.filter(pk=survivor.pk).update(name=normalized)


class Migration(migrations.Migration):

    dependencies = [
        ("study_content", "0002_tag_card_tags"),
    ]

    operations = [
        migrations.RunPython(merge_duplicate_tags, migrations.RunPython.noop),
    ]
