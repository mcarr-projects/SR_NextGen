from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.forms import modelform_factory
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from study_content.models import Card, Tag, TagManager, TagQuerySet, normalize_tag_name


class TagNormalizationTests(TestCase):
    def setUp(self):
        self.author = get_user_model().objects.create(email="author@example.com")
        self.client.force_login(self.author)
        self.url = reverse("study_content:add_card")

    def post_card(self, tag_names):
        return self.client.post(self.url, {
            "question": "What is the capital of Japan?",
            "answer": "Tokyo",
            "length": "short",
            "grading_type": "binary",
            "tag_names": tag_names,
        })

    def test_normalize_capitalizes_first_letters_and_keeps_the_rest(self):
        self.assertEqual(normalize_tag_name("  machine   learning "), "Machine Learning")
        self.assertEqual(normalize_tag_name("SQL"), "SQL")
        self.assertEqual(normalize_tag_name("postgreSQL"), "PostgreSQL")
        self.assertEqual(normalize_tag_name("c++"), "C++")

    def test_new_tags_are_saved_normalized(self):
        self.post_card("world  geography, japan, postgreSQL, c++")
        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["C++", "Japan", "PostgreSQL", "World Geography"],
        )

    def test_existing_tag_is_reused_regardless_of_case(self):
        existing = Tag.objects.create(name="SQL")
        self.post_card("sql")
        self.assertEqual(Tag.objects.count(), 1)
        self.assertEqual(list(Card.objects.get().tags.all()), [existing])

    def test_case_variants_in_one_entry_become_one_tag(self):
        self.post_card("Python, python, PYTHON")
        card = Card.objects.get()
        self.assertEqual([t.name for t in card.tags.all()], ["Python"])
        self.assertEqual(Tag.objects.count(), 1)

    def test_database_rejects_case_only_duplicates(self):
        # "PYTHON" stays distinct from "Python" after normalization, so only
        # the case-insensitive constraint (not unique=True) can reject it.
        Tag.objects.create(name="Python")
        with self.assertRaisesMessage(
            IntegrityError, "study_content_tag_name_case_insensitive_unique",
        ), transaction.atomic():
            Tag.objects.create(name="PYTHON")

    def test_existing_tag_is_reused_despite_different_spacing(self):
        existing = Tag.objects.create(name="Machine Learning")
        self.post_card("  machine    LEARNING ")
        self.assertEqual(Tag.objects.count(), 1)
        self.assertEqual(list(Card.objects.get().tags.all()), [existing])

    def test_simulated_lost_race_returns_the_existing_tag(self):
        # Covers only the recovery path. Nothing here runs concurrently: the
        # first lookup is patched to miss a tag that already exists, so the
        # insert fails as it would after losing a race to another request.
        winner = Tag.objects.create(name="Python")
        real_first = TagQuerySet.first
        calls = []

        def first(queryset):
            calls.append(1)
            return None if len(calls) == 1 else real_first(queryset)

        with patch.object(TagQuerySet, "first", first):
            tag, created = Tag.objects.get_or_create_normalized("PYTHON")

        self.assertEqual((tag, created), (winner, False))
        self.assertEqual(Tag.objects.count(), 1)

    def test_unicode_matching_is_the_same_in_one_entry_and_across_entries(self):
        # Python's casefold() treats these as equal, but the database's
        # LOWER() does not. Both paths must follow the database.
        self.post_card("Straße, STRASSE")
        self.post_card("strasse")
        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["STRASSE", "Straße"],
        )
        self.assertEqual(
            Card.objects.order_by("id").last().tags.get().name, "STRASSE",
        )

    def test_model_form_normalizes_before_checking_uniqueness(self):
        Tag.objects.create(name="Machine Learning")
        TagForm = modelform_factory(Tag, fields=["name"])
        for name in ("machine   learning", "MACHINE LEARNING"):
            with self.subTest(name=name):
                self.assertEqual(
                    TagForm(data={"name": name}).non_field_errors(),
                    ["A tag with this name already exists."],
                )
        self.assertEqual(Tag.objects.count(), 1)

    def test_card_is_not_saved_if_tag_assignment_fails(self):
        with patch.object(
            TagManager, "get_or_create_normalized", side_effect=RuntimeError("boom"),
        ), self.assertRaises(RuntimeError):
            self.post_card("history")
        self.assertFalse(Card.objects.exists())

    def test_blank_entries_are_ignored(self):
        self.post_card(" , history,, ")
        self.assertEqual([t.name for t in Card.objects.get().tags.all()], ["History"])

    def test_quoted_tag_can_contain_a_comma(self):
        for tag_names in (
            '"Paris, France", history',
            'history,"Paris, France"',
            'history, "Paris, France"',
        ):
            with self.subTest(tag_names=tag_names):
                Card.objects.all().delete()
                Tag.objects.all().delete()
                self.assertRedirects(self.post_card(tag_names), self.url)
                self.assertEqual(
                    sorted(t.name for t in Card.objects.get().tags.all()),
                    ["History", "Paris, France"],
                )

    def test_invalid_tag_entry_saves_no_card_or_tag(self):
        for tag_names, error in (
            ('history, "unclosed', "Enter valid comma-separated tags."),
            (f"history, {'x' * 101}", "Each tag must be at most 100 characters."),
        ):
            with self.subTest(error=error):
                self.assertContains(self.post_card(tag_names), error)
                self.assertFalse(Card.objects.exists())
                self.assertFalse(Tag.objects.exists())

    def test_browse_lists_one_tag_after_mixed_case_entries(self):
        self.post_card("history")
        self.post_card("HISTORY")
        self.assertEqual(Card.objects.count(), 2)
        response = self.client.get(reverse("study_content:card_browse"))
        self.assertEqual([t.name for t in response.context["tags"]], ["History"])


class MergeDuplicateTagsMigrationTests(TransactionTestCase):
    migrate_from = ("study_content", "0002_tag_card_tags")
    migrate_to = ("study_content", "0003_merge_duplicate_tags")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps

        Tag = old_apps.get_model("study_content", "Tag")
        Card = old_apps.get_model("study_content", "Card")

        # accounts stays fully migrated, so use the current User model.
        author = get_user_model().objects.create(email="author@example.com")
        self.python_lower = Tag.objects.create(name="python")
        python_title = Tag.objects.create(name="Python")
        python_spaced = Tag.objects.create(name=" python ")
        Tag.objects.create(name="machine   learning")
        Tag.objects.create(name="SQL")

        def make_card(question, tags):
            card = Card.objects.create(
                author_id=author.pk, question=question, answer="A", grading_type="binary",
            )
            card.tags.set(tags)
            return card

        self.card_both = make_card("Q1", [self.python_lower, python_title])
        self.card_title = make_card("Q2", [python_title])
        self.card_spaced = make_card("Q3", [python_spaced])

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([self.migrate_to])
        self.apps = executor.loader.project_state([self.migrate_to]).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_duplicates_merge_into_oldest_tag_with_normalized_names(self):
        Tag = self.apps.get_model("study_content", "Tag")
        Card = self.apps.get_model("study_content", "Card")

        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["Machine Learning", "Python", "SQL"],
        )
        python = Tag.objects.get(name="Python")
        self.assertEqual(python.pk, self.python_lower.pk)
        for card_id in (self.card_both.pk, self.card_title.pk, self.card_spaced.pk):
            self.assertEqual(
                list(Card.objects.get(pk=card_id).tags.values_list("pk", flat=True)),
                [python.pk],
            )
