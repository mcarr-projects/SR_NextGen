from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.forms import modelform_factory
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from .models import Card, Deck, Tag, TagManager, TagQuerySet, normalize_tag_name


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


class CardDeprecationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.author = User.objects.create(email="author@example.com")
        self.other = User.objects.create(email="other@example.com")
        self.card = self.make_card("Old question")
        self.url = reverse("study_content:deprecate_card", args=[self.card.pk])
        self.browse_url = reverse("study_content:card_browse")
        self.client.force_login(self.author)

    def make_card(self, question, **kwargs):
        return Card.objects.create(
            author=self.author, question=question, answer="A",
            grading_type="binary", **kwargs,
        )

    def assert_deprecated(self, expected):
        self.card.refresh_from_db()
        self.assertEqual(self.card.is_deprecated, expected)

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for method in (self.client.get, self.client.post):
            self.assertRedirects(
                method(self.url), f"{reverse('login')}?next={self.url}",
            )
        self.assert_deprecated(False)

    def test_get_asks_for_confirmation_without_deprecating(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Old question")
        self.assert_deprecated(False)

    def test_author_can_deprecate_and_card_is_kept(self):
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, self.browse_url)
        self.assertContains(response, "Card Deprecated")
        self.assertNotContains(response, "Old question")
        self.assert_deprecated(True)
        self.assertEqual(self.card.question, "Old question")

    def test_staff_can_deprecate_another_users_card(self):
        staff = get_user_model().objects.create(email="staff@example.com", is_staff=True)
        self.client.force_login(staff)
        self.assertContains(self.client.get(self.browse_url), self.url)
        self.assertRedirects(self.client.post(self.url), self.browse_url)
        self.assert_deprecated(True)

    def test_other_non_staff_user_is_refused(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assert_deprecated(False)

    def test_unknown_card_is_not_found(self):
        url = reverse("study_content:deprecate_card", args=[self.card.pk + 1])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_browse_hides_deprecated_cards_unless_asked(self):
        old = self.make_card("Retired question", is_deprecated=True)
        response = self.client.get(self.browse_url)
        self.assertEqual(list(response.context["cards"]), [self.card])
        response = self.client.get(self.browse_url, {"show_deprecated": "1"})
        self.assertEqual(list(response.context["cards"]), [self.card, old])
        self.assertContains(response, "[Deprecated] Retired question")

    def test_deprecated_filter_combines_with_tags(self):
        tag = Tag.objects.create(name="History")
        old = self.make_card("Retired question", is_deprecated=True)
        old.tags.add(tag)
        response = self.client.get(self.browse_url, {"tag": "History"})
        self.assertEqual(list(response.context["cards"]), [])
        response = self.client.get(
            self.browse_url, {"tag": "History", "show_deprecated": "1"},
        )
        self.assertEqual(list(response.context["cards"]), [old])

    def test_link_is_hidden_from_other_users_and_on_deprecated_cards(self):
        self.assertContains(self.client.get(self.browse_url), self.url)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(self.browse_url), self.url)
        self.client.force_login(self.author)
        self.client.post(self.url)
        response = self.client.get(self.browse_url, {"show_deprecated": "1"})
        self.assertNotContains(response, self.url)


class CardHtmlEscapingTests(TestCase):
    """Cards may contain HTML code examples, which must display literally."""

    def test_html_like_card_text_is_escaped(self):
        author = get_user_model().objects.create(email="author@example.com")
        self.client.force_login(author)
        text_fields = ("question", "answer", "grading_criteria", "llm_grading_info")
        card = Card.objects.create(
            author=author, grading_type="binary",
            **{name: f"<img src=x id={name}>" for name in text_fields},
        )
        card.tags.add(Tag.objects.create(name="<b>Tag</b>"))

        response = self.client.get(reverse("study_content:card_browse"))
        for name in text_fields:
            with self.subTest(field=name):
                self.assertContains(response, f"&lt;img src=x id={name}&gt;")
                self.assertNotContains(response, f"<img src=x id={name}>")
        self.assertContains(response, "&lt;b&gt;Tag&lt;/b&gt;")
        self.assertNotContains(response, "<b>Tag</b>")

        response = self.client.get(
            reverse("study_content:deprecate_card", args=[card.pk]),
        )
        self.assertContains(response, "&lt;img src=x id=question&gt;")
        self.assertNotContains(response, "<img src=x id=question>")


class DeckTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.owner = User.objects.create(email="owner@example.com")
        self.other = User.objects.create(email="other@example.com")
        self.deck = Deck.objects.create(owner=self.owner, name="Geography")
        self.card = self.make_card("First question")
        self.manage_url = reverse("study_content:manage_decks")
        self.deck_url = reverse("study_content:deck_detail", args=[self.deck.pk])
        self.client.force_login(self.staff)

    def make_card(self, question, **kwargs):
        return Card.objects.create(
            author=self.other, question=question, answer="A",
            grading_type="binary", **kwargs,
        )

    def post_cards(self, action, *cards):
        return self.client.post(
            self.deck_url,
            {"action": action, "cards": [card.pk for card in cards]},
            follow=True,
        )

    def rename(self, name):
        return self.client.post(
            self.deck_url, {"action": "rename", "name": name}, follow=True,
        )

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for url in (self.manage_url, self.deck_url):
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_navigation_links_to_manage_decks(self):
        self.assertContains(
            self.client.get(reverse("home")), f'href="{self.manage_url}"',
        )

    def make_private(self):
        self.deck.visibility = Deck.Visibility.PRIVATE
        self.deck.save()

    def assert_deck_unchanged_by_edits(self, status_code):
        """The signed-in user's direct requests are all refused."""
        used, unused = self.card, self.make_card("Second question")
        self.deck.cards.set([used])
        for response in (
            self.post_cards("add", unused),
            self.post_cards("remove", used),
            self.rename("Mine now"),
        ):
            self.assertEqual(response.status_code, status_code)
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "Geography")
        self.assertEqual(list(self.deck.cards.all()), [used])

    def test_staff_can_create_a_deck(self):
        response = self.client.post(self.manage_url, {"name": "  History "}, follow=True)
        self.assertRedirects(response, self.manage_url)
        self.assertContains(response, "Deck Created")
        deck = Deck.objects.get(name="History")
        self.assertEqual(deck.owner, self.staff)
        self.assertContains(
            response, reverse("study_content:deck_detail", args=[deck.pk]),
        )

    def test_non_staff_user_cannot_create_a_deck(self):
        self.client.force_login(self.other)
        response = self.client.get(self.manage_url)
        self.assertContains(response, "Geography")
        self.assertNotContains(response, "<form")
        response = self.client.post(self.manage_url, {"name": "History"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Deck.objects.get(), self.deck)

    def test_blank_name_is_rejected(self):
        response = self.client.post(self.manage_url, {"name": "   "})
        self.assertContains(response, "This field is required.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_duplicate_name_is_rejected_regardless_of_case(self):
        Deck.objects.filter(pk=self.deck.pk).update(owner=self.staff)
        response = self.client.post(self.manage_url, {"name": "geography"})
        self.assertContains(response, "You already have a deck with this name.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_two_users_can_use_the_same_name(self):
        self.client.post(self.manage_url, {"name": "Geography"})
        self.assertTrue(self.staff.decks.filter(name="Geography").exists())

    def test_list_shows_everyones_published_decks_sorted_by_name(self):
        algebra = Deck.objects.create(owner=self.owner, name="algebra")
        biology = Deck.objects.create(owner=self.other, name="Biology")
        response = self.client.get(self.manage_url)
        self.assertEqual(
            list(response.context["decks"]), [algebra, biology, self.deck],
        )

    def test_deck_pages_do_not_show_owner_emails(self):
        for url in (self.manage_url, self.deck_url):
            self.assertNotContains(self.client.get(url), self.owner.email)

    def test_new_decks_are_published(self):
        self.client.post(self.manage_url, {"name": "History"})
        self.assertEqual(Deck.objects.get(name="History").visibility, "published")

    def test_private_deck_is_visible_only_to_owner_and_staff(self):
        self.make_private()
        for user, visible in (
            (self.owner, True), (self.staff, True), (self.other, False),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(
                    self.deck in self.client.get(self.manage_url).context["decks"],
                    visible,
                )
                self.assertEqual(
                    self.client.get(self.deck_url).status_code, 200 if visible else 404,
                )

    def test_staff_can_rename_a_deck_they_do_not_own(self):
        response = self.rename("  World Geography ")
        self.assertRedirects(response, self.deck_url)
        self.assertContains(response, "Deck Renamed")
        self.deck.refresh_from_db()
        self.assertEqual(
            (self.deck.name, self.deck.owner), ("World Geography", self.owner),
        )

    def test_deck_name_can_change_only_in_case(self):
        self.rename("GEOGRAPHY")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "GEOGRAPHY")

    def test_renaming_to_a_blank_or_taken_name_is_rejected(self):
        Deck.objects.create(owner=self.owner, name="History")
        self.assertContains(self.rename(" "), "This field is required.")
        self.assertContains(
            self.rename("history"), "owner already has a deck with this name.",
        )
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "Geography")

    def test_non_staff_owner_can_view_but_not_edit_a_published_deck(self):
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(self.deck_url), "<form")
        self.assert_deck_unchanged_by_edits(403)

    def test_non_staff_owner_can_edit_a_private_deck(self):
        self.make_private()
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.deck_url), "Add Selected Cards")
        self.post_cards("add", self.card)
        self.assertEqual(list(self.deck.cards.all()), [self.card])
        self.post_cards("remove", self.card)
        self.assertFalse(self.deck.cards.exists())
        self.rename("My Geography")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "My Geography")

    def test_staff_can_edit_another_users_private_deck(self):
        self.make_private()
        self.post_cards("add", self.card)
        self.assertEqual(list(self.deck.cards.all()), [self.card])

    def test_other_non_staff_user_can_view_but_not_edit(self):
        self.deck.cards.add(self.card)
        self.client.force_login(self.other)
        response = self.client.get(self.deck_url)
        self.assertContains(response, "First question")
        self.assertNotContains(response, "<form")
        self.assert_deck_unchanged_by_edits(403)

    def test_other_non_staff_user_cannot_edit_a_private_deck(self):
        self.make_private()
        self.client.force_login(self.other)
        self.assert_deck_unchanged_by_edits(404)

    def test_missing_or_unknown_action_is_rejected(self):
        data = {"cards": [self.card.pk], "name": "Changed"}
        for extra in ({}, {"action": ""}, {"action": "ADD"}, {"action": "delete"}):
            with self.subTest(extra=extra):
                response = self.client.post(self.deck_url, {**data, **extra})
                self.assertEqual(response.status_code, 400)
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "Geography")
        self.assertFalse(self.deck.cards.exists())

    def test_cards_can_be_added_and_removed(self):
        second = self.make_card("Second question")
        third = self.make_card("Third question")

        response = self.post_cards("add", self.card, second)
        self.assertRedirects(response, self.deck_url)
        self.assertContains(response, "Cards Added")
        self.assertEqual(list(response.context["used_cards"]), [self.card, second])
        self.assertEqual(list(response.context["available_cards"]), [third])

        response = self.post_cards("remove", self.card)
        self.assertContains(response, "Cards Removed")
        self.assertEqual(list(response.context["used_cards"]), [second])
        self.assertEqual(list(response.context["available_cards"]), [self.card, third])
        self.assertTrue(Card.objects.filter(pk=self.card.pk).exists())

    def test_adding_nothing_shows_an_error(self):
        self.assertContains(self.post_cards("add"), "Select at least one card.")

    def test_adding_a_card_twice_keeps_one_copy(self):
        self.post_cards("add", self.card)
        response = self.post_cards("add", self.card)
        self.assertContains(response, "no longer available")
        self.assertEqual(self.deck.cards.count(), 1)

    def test_deprecated_cards_are_hidden_and_cannot_be_added(self):
        retired = self.make_card("Retired question", is_deprecated=True)
        self.assertNotContains(self.client.get(self.deck_url), "Retired question")
        self.assertContains(self.post_cards("add", retired), "no longer available")
        self.assertFalse(self.deck.cards.exists())

        self.deck.cards.add(self.card)
        self.assertContains(self.client.get(self.manage_url), "(1 card)")
        self.card.is_deprecated = True
        self.card.save()
        self.assertNotContains(self.client.get(self.deck_url), "First question")
        self.assertContains(self.client.get(self.manage_url), "(0 cards)")

    def test_html_like_text_is_escaped(self):
        Deck.objects.filter(pk=self.deck.pk).update(name="<b>Deck</b>")
        self.make_card("<img src=x>")
        self.assertNotContains(self.client.get(self.manage_url), "<b>Deck</b>")
        response = self.client.get(self.deck_url)
        self.assertNotContains(response, "<b>Deck</b>")
        self.assertNotContains(response, "<img src=x>")

    def test_admin_can_view_a_deck_and_reports_duplicate_names(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        url = reverse("admin:study_content_deck_change", args=[self.deck.pk])
        self.assertContains(self.client.get(url), "Geography")
        response = self.client.post(reverse("admin:study_content_deck_add"), {
            "owner": self.owner.pk, "name": "GEOGRAPHY", "visibility": "published",
            "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
        })
        self.assertContains(response, "This user already has a deck with this name.")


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
