from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from .models import Card, Tag, normalize_tag_name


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
        Tag.objects.create(name="Python")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name="python")

    def test_browse_lists_one_tag_after_mixed_case_entries(self):
        self.post_card("history")
        self.post_card("History")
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
