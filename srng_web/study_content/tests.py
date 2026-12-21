from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.forms import modelform_factory
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from .models import Card, Tag, TagManager, TagQuerySet, normalize_tag_name


class CardCreationTests(TestCase):
    def test_anonymous_visitor_is_redirected_to_login(self):
        url = reverse("study_content:add_card")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_signed_in_user_can_save_a_card(self):
        author = get_user_model().objects.create(email="author@example.com")
        self.client.force_login(author)
        url = reverse("study_content:add_card")
        response = self.client.post(url, {
            "question": "What is the capital of Japan?",
            "answer": "Tokyo",
            "length": "short",
            "grading_type": "binary",
        })

        self.assertRedirects(response, url)
        card = Card.objects.get()
        self.assertEqual(card.author, author)
        self.assertEqual(card.question, "What is the capital of Japan?")
        self.assertEqual(card.answer, "Tokyo")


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
        self.post_card("world  geography, japan")
        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["Japan", "World Geography"],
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

    def test_database_rejects_case_only_duplicates(self):
        # "PYTHON" stays distinct from "Python" after normalization, so only
        # the case-insensitive constraint (not unique=True) can reject it.
        Tag.objects.create(name="Python")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name="PYTHON")

    def test_existing_tag_is_reused_despite_different_spacing(self):
        existing = Tag.objects.create(name="Machine Learning")
        self.post_card("  machine    LEARNING ")
        self.assertEqual(Tag.objects.count(), 1)
        self.assertEqual(list(Card.objects.get().tags.all()), [existing])

    def test_concurrent_creation_returns_the_other_requests_tag(self):
        # Simulate losing the race: the first lookup misses, then another
        # request's "Python" exists by the time this one inserts.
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
            form = TagForm(data={"name": name})
            self.assertFalse(form.is_valid(), name)
        self.assertEqual(Tag.objects.count(), 1)

    def test_card_is_not_saved_if_tag_assignment_fails(self):
        with patch.object(
            TagManager, "get_or_create_normalized", side_effect=RuntimeError("boom"),
        ), self.assertRaises(RuntimeError):
            self.post_card("history")
        self.assertFalse(Card.objects.exists())

    def test_browse_lists_one_tag_after_mixed_case_entries(self):
        self.post_card("history")
        self.post_card("History")
        response = self.client.get(reverse("study_content:card_browse"))
        self.assertEqual([t.name for t in response.context["tags"]], ["History"])


class CardAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(self.admin)
        self.data = {
            "author": self.admin.pk,
            "question": "New question",
            "answer": "New answer",
            "grading_criteria": "New criteria",
            "llm_grading_info": "New info",
            "length": "short",
            "grading_type": "binary",
        }

    def test_existing_card_content_is_locked_but_other_fields_save(self):
        card = Card.objects.create(
            author=self.admin, question="Q", answer="A", grading_criteria="C",
            llm_grading_info="I", grading_type="binary",
        )
        tag = Tag.objects.create(name="History")
        url = reverse("admin:study_content_card_change", args=[card.pk])

        fields = self.client.get(url).context["adminform"].form.fields
        for name in ("question", "answer", "grading_type", "grading_criteria"):
            self.assertNotIn(name, fields)

        response = self.client.post(
            url, {
                **self.data, "grading_type": "scaled",
                "tags": [tag.pk], "is_deprecated": "on",
            },
        )
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card.refresh_from_db()
        self.assertEqual(
            (card.question, card.answer, card.grading_type, card.grading_criteria),
            ("Q", "A", "binary", "C"),
        )
        self.assertEqual(card.llm_grading_info, "New info")
        self.assertEqual(list(card.tags.all()), [tag])
        self.assertTrue(card.is_deprecated)

    def test_new_card_can_still_be_added(self):
        response = self.client.post(reverse("admin:study_content_card_add"), self.data)
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card = Card.objects.get()
        self.assertEqual(
            (card.question, card.answer, card.grading_criteria),
            ("New question", "New answer", "New criteria"),
        )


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
