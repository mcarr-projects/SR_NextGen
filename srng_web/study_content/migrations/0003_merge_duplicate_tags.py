from django.db import migrations


def _normalize(name):
    # Frozen copy of study_content.models.normalize_tag_name, so later changes
    # to that function don't change what this migration does.
    return " ".join(word[:1].upper() + word[1:] for word in name.split())


def _database_lower(connection, names):
    """LOWER() each name in the database.

    Grouping uses the same LOWER() as the unique constraint added in 0004,
    so every pair the constraint would reject is merged here, whatever the
    database collation does with non-ASCII text.
    """
    if not names:
        return []
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT LOWER(n) FROM unnest(%s::text[]) WITH ORDINALITY AS t(n, i) ORDER BY i",
            [names],
        )
        return [row[0] for row in cursor.fetchall()]


def merge_duplicate_tags(apps, schema_editor):
    """Normalize tag names and merge tags that differ only by case or spacing.

    The oldest tag in each group survives with its name normalized. Cards on
    the other tags move to it, then the other tags are deleted.

    This changes data one way: the reverse is a no-op, so merged tags and
    their original spellings are not restored if the migration is rolled back.
    """
    Tag = apps.get_model("study_content", "Tag")
    CardTag = apps.get_model("study_content", "Card").tags.through

    tags = list(Tag.objects.order_by("id"))
    keys = _database_lower(
        schema_editor.connection, [_normalize(tag.name) for tag in tags]
    )
    groups = {}
    for key, tag in zip(keys, tags):
        groups.setdefault(key, []).append(tag)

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
