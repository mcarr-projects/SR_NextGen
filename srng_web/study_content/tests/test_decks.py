from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from study_content.models import Card, Deck, DeckCard


class DeckTestCase(TestCase):
    """Shared users, deck and request helpers for the deck tests."""

    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.owner = User.objects.create(email="owner@example.com")
        # Neither the deck's owner nor the author or owner of any card.
        self.other = User.objects.create(email="other@example.com")
        self.author = User.objects.create(email="author@example.com")
        self.deck = Deck.objects.create(author=self.owner, owner=self.owner, name="Geography")
        self.card = self.make_card("First question")
        self.manage_url = reverse("study_content:manage_decks")
        self.deck_url = reverse("study_content:deck_detail", args=[self.deck.pk])
        self.client.force_login(self.staff)

    def make_card(self, question, **kwargs):
        return Card.objects.create(**{
            "author": self.author, "owner": self.author, "question": question,
            "answer": "A", "grading_type": "binary", "visibility": "published",
            **kwargs,
        })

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


class DeckAccessTests(DeckTestCase):
    def make_private(self):
        self.deck.visibility = Deck.Visibility.PRIVATE
        self.deck.save()

    def assert_deck_unchanged_by_edits(self, status_code):
        """The signed-in user's direct requests are all refused."""
        used, unused = self.card, self.make_card("Second question")
        self.deck.cards.set([used])
        for name, edit in (
            ("add", lambda: self.post_cards("add", unused)),
            ("remove", lambda: self.post_cards("remove", used)),
            ("rename", lambda: self.rename("Mine now")),
        ):
            with self.subTest(edit=name):
                self.assertEqual(edit().status_code, status_code)
                self.deck.refresh_from_db()
                self.assertEqual(self.deck.name, "Geography")
                self.assertEqual(list(self.deck.cards.all()), [used])

    def test_list_shows_everyones_published_decks_sorted_by_name(self):
        algebra = Deck.objects.create(author=self.owner, owner=self.owner, name="algebra")
        biology = Deck.objects.create(author=self.other, owner=self.other, name="Biology")
        for user in (self.staff, self.owner, self.other):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(self.manage_url)
                self.assertEqual(
                    list(response.context["decks"]), [algebra, biology, self.deck],
                )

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

    def test_staff_can_rename_and_empty_another_users_private_deck(self):
        self.make_private()
        self.deck.cards.add(self.card)
        self.post_cards("remove", self.card)
        self.assertFalse(self.deck.cards.exists())
        self.rename("World Geography")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "World Geography")

    def test_non_staff_owner_can_view_but_not_edit_a_published_deck(self):
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(self.deck_url), "<form")
        self.assert_deck_unchanged_by_edits(403)

    def test_non_staff_owner_can_edit_a_private_deck(self):
        self.make_private()
        self.client.force_login(self.owner)
        card = self.make_card("My question", owner=self.owner, visibility="private")
        self.assertContains(self.client.get(self.deck_url), "Add Selected Cards")
        self.post_cards("add", card)
        self.assertEqual(list(self.deck.cards.all()), [card])
        self.post_cards("remove", card)
        self.assertFalse(self.deck.cards.exists())
        self.rename("My Geography")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "My Geography")

    def test_other_non_staff_user_can_view_but_not_edit(self):
        self.deck.cards.add(self.card)
        self.make_card("Unused question")
        self.client.force_login(self.other)
        response = self.client.get(self.deck_url)
        self.assertContains(response, "First question")
        self.assertNotContains(response, "Unused question")
        self.assertNotContains(response, "<form")
        self.assert_deck_unchanged_by_edits(403)

    def test_other_non_staff_user_cannot_edit_a_private_deck(self):
        self.make_private()
        self.client.force_login(self.other)
        self.assert_deck_unchanged_by_edits(404)

    def test_private_deck_does_not_hide_its_cards_from_the_card_browser(self):
        self.make_private()
        card = self.make_card("Private deck question")
        self.deck.cards.add(card)
        self.client.force_login(self.other)
        response = self.client.get(reverse("study_content:card_browse"))
        self.assertContains(response, "Private deck question")


class DeckCardPrivacyTests(DeckTestCase):
    def setUp(self):
        super().setUp()
        self.private = {
            user: self.make_card(
                f"Private to {user.email}", owner=user, visibility="private",
            ) for user in (self.staff, self.owner, self.other)
        }

    def test_private_cards_in_a_deck_are_shown_only_to_their_owner(self):
        # The pages never allow this, but the database does.
        self.deck.cards.add(self.card, self.private[self.owner])
        for visibility in ("published", "private"):
            Deck.objects.filter(pk=self.deck.pk).update(visibility=visibility)
            for user, expected, count in (
                (self.owner, [self.card, self.private[self.owner]], "(2 cards)"),
                (self.staff, [self.card], "(1 card)"),
            ):
                with self.subTest(visibility=visibility, user=user.email):
                    self.client.force_login(user)
                    response = self.client.get(self.deck_url)
                    self.assertEqual(list(response.context["used_cards"]), expected)
                    self.assertContains(self.client.get(self.manage_url), count)

    def assert_only_these_can_be_added(self, *allowed):
        response = self.client.get(self.deck_url)
        self.assertEqual(list(response.context["available_cards"]), list(allowed))
        for card in Card.objects.all():
            with self.subTest(card=card.question):
                self.deck.cards.clear()
                response = self.post_cards("add", card)
                self.assertContains(
                    response,
                    "Cards Added" if card in allowed else "no longer available",
                )
                self.assertEqual(self.deck.cards.exists(), card in allowed)

    def test_published_deck_accepts_only_published_cards(self):
        self.assert_only_these_can_be_added(self.card)

    def test_private_deck_accepts_only_its_owners_private_cards(self):
        Deck.objects.filter(pk=self.deck.pk).update(visibility="private")
        self.client.force_login(self.owner)
        self.assert_only_these_can_be_added(self.private[self.owner])

    def test_staff_cannot_add_cards_to_another_users_private_deck(self):
        Deck.objects.filter(pk=self.deck.pk).update(visibility="private")
        self.assert_only_these_can_be_added()


class DeckCreationDisplayAndRejectedRequestTests(DeckTestCase):
    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for url in (self.manage_url, self.deck_url):
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_navigation_links_to_manage_decks(self):
        self.assertContains(
            self.client.get(reverse("home")), f'href="{self.manage_url}"',
        )

    def test_staff_can_create_a_deck(self):
        response = self.client.post(self.manage_url, {"name": "  History "}, follow=True)
        self.assertRedirects(response, self.manage_url)
        self.assertContains(response, "Deck Created")
        deck = Deck.objects.get(name="History")
        self.assertEqual((deck.author, deck.owner), (self.staff, self.staff))
        self.assertContains(
            response, reverse("study_content:deck_detail", args=[deck.pk]),
        )

    def test_new_decks_are_published(self):
        self.client.post(self.manage_url, {"name": "History"})
        self.assertEqual(Deck.objects.get(name="History").visibility, "published")

    def test_non_staff_user_cannot_create_a_deck(self):
        self.client.force_login(self.other)
        response = self.client.get(self.manage_url)
        self.assertContains(response, "Geography")
        self.assertNotContains(response, "<form")
        response = self.client.post(self.manage_url, {"name": "History"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Deck.objects.get(), self.deck)

    def test_deck_pages_do_not_show_owner_emails(self):
        for user in (self.staff, self.owner, self.other):
            self.client.force_login(user)
            for url in (self.manage_url, self.deck_url):
                with self.subTest(user=user.email, url=url):
                    response = self.client.get(url)
                    self.assertContains(response, "Geography")
                    self.assertNotContains(response, self.owner.email)

    def test_missing_or_unknown_action_is_rejected(self):
        unused = self.make_card("Second question")
        self.deck.cards.add(self.card)
        data = {"cards": [self.card.pk, unused.pk], "name": "Changed"}
        for extra in ({}, {"action": ""}, {"action": "ADD"}, {"action": "delete"}):
            with self.subTest(extra=extra):
                response = self.client.post(self.deck_url, {**data, **extra})
                self.assertEqual(response.status_code, 400)
                self.deck.refresh_from_db()
                self.assertEqual(self.deck.name, "Geography")
                self.assertEqual(list(self.deck.cards.all()), [self.card])

    def test_html_like_text_is_escaped(self):
        Deck.objects.filter(pk=self.deck.pk).update(name="<b>Deck</b>")
        self.make_card("<img src=available>")
        self.deck.cards.add(self.make_card("<img src=used>"))
        used, available = "&lt;img src=used&gt;", "&lt;img src=available&gt;"
        for user, url, escaped in (
            (self.staff, self.manage_url, []),
            (self.staff, self.deck_url, [used, available]),
            (self.other, self.deck_url, [used]),
        ):
            with self.subTest(user=user.email, url=url):
                self.client.force_login(user)
                response = self.client.get(url)
                for text in ("&lt;b&gt;Deck&lt;/b&gt;", *escaped):
                    self.assertContains(response, text)
                self.assertNotContains(response, "<b>Deck</b>")
                self.assertNotContains(response, "<img")

    def test_admin_can_filter_decks_by_owner(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        Deck.objects.create(author=admin, owner=admin, name="Biology")
        self.client.force_login(admin)
        response = self.client.get(
            reverse("admin:study_content_deck_changelist"),
            {"owner__id__exact": self.owner.pk},
        )
        self.assertEqual(list(response.context["cl"].queryset), [self.deck])

    def test_admin_can_set_a_decks_author_only_when_adding_it(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        changelist = reverse("admin:study_content_deck_changelist")
        data = {
            "author": self.author.pk, "owner": self.owner.pk, "name": "Biology",
            "visibility": "published",
            "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
        }
        response = self.client.post(reverse("admin:study_content_deck_add"), data)
        self.assertRedirects(response, changelist)
        deck = Deck.objects.get(name="Biology")
        self.assertEqual((deck.author, deck.owner), (self.author, self.owner))

        url = reverse("admin:study_content_deck_change", args=[deck.pk])
        form = self.client.get(url).context["adminform"]
        self.assertIn("author", form.readonly_fields)
        self.assertNotIn("author", form.form.fields)
        response = self.client.post(url, {**data, "author": self.other.pk})
        self.assertRedirects(response, changelist)
        deck.refresh_from_db()
        self.assertEqual(deck.author, self.author)

    def test_admin_can_view_a_deck_and_reports_duplicate_names(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        url = reverse("admin:study_content_deck_change", args=[self.deck.pk])
        self.assertContains(self.client.get(url), "Geography")
        response = self.client.post(reverse("admin:study_content_deck_add"), {
            "author": self.owner.pk, "owner": self.owner.pk, "name": "GEOGRAPHY", "visibility": "published",
            "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
        })
        self.assertContains(response, "This user already has a deck with this name.")


class DeckNameAndMembershipTests(DeckTestCase):
    def test_blank_name_is_rejected(self):
        response = self.client.post(self.manage_url, {"name": "   "})
        self.assertContains(response, "This field is required.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_name_longer_than_100_characters_is_rejected(self):
        response = self.client.post(self.manage_url, {"name": "x" * 101})
        self.assertContains(response, "at most 100 characters")
        self.assertEqual(Deck.objects.count(), 1)
        self.assertContains(self.rename("x" * 101), "at most 100 characters")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "Geography")

    def test_duplicate_name_is_rejected_regardless_of_case(self):
        Deck.objects.filter(pk=self.deck.pk).update(owner=self.staff)
        response = self.client.post(self.manage_url, {"name": "geography"})
        self.assertContains(response, "You already have a deck with this name.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_two_users_can_use_the_same_name(self):
        self.client.post(self.manage_url, {"name": "Geography"})
        self.assertCountEqual(
            Deck.objects.values_list("owner", "name"),
            [(self.owner.pk, "Geography"), (self.staff.pk, "Geography")],
        )

    def test_deck_name_can_change_only_in_case(self):
        self.rename("GEOGRAPHY")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "GEOGRAPHY")

    def test_renaming_to_a_blank_or_taken_name_is_rejected(self):
        Deck.objects.create(author=self.owner, owner=self.owner, name="History")
        for name, error in (
            (" ", "This field is required."),
            ("history", "owner already has a deck with this name."),
        ):
            with self.subTest(name=name):
                self.assertContains(self.rename(name), error)
                self.deck.refresh_from_db()
                self.assertEqual(self.deck.name, "Geography")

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

    def test_removing_a_card_that_is_not_in_the_deck_shows_an_error(self):
        self.deck.cards.add(self.card)
        response = self.post_cards("remove", self.make_card("Second question"))
        self.assertContains(response, "no longer available")
        self.assertEqual(list(self.deck.cards.all()), [self.card])

    def test_deprecated_cards_are_hidden_and_cannot_be_added(self):
        retired = self.make_card("Retired question", is_deprecated=True)
        self.assertNotContains(self.client.get(self.deck_url), "Retired question")
        self.deck.cards.add(self.card)
        self.assertContains(self.post_cards("add", retired), "no longer available")
        self.assertEqual(list(self.deck.cards.all()), [self.card])

        self.assertContains(self.client.get(self.manage_url), "(1 card)")
        self.card.is_deprecated = True
        self.card.save()
        self.assertNotContains(self.client.get(self.deck_url), "First question")
        self.assertContains(self.client.get(self.manage_url), "(0 cards)")


class DeckDataIntegrityTests(DeckTestCase):
    """The deck rules documented in MODELS.md, independent of the pages."""

    def setUp(self):
        super().setUp()
        self.second_deck = Deck.objects.create(author=self.other, owner=self.other, name="History")
        self.deck.cards.add(self.card)
        self.second_deck.cards.add(self.card)

    def used_cards(self, deck):
        url = reverse("study_content:deck_detail", args=[deck.pk])
        return list(self.client.get(url).context["used_cards"])

    def test_removing_a_card_from_one_deck_leaves_it_in_another(self):
        self.post_cards("remove", self.card)
        self.assertEqual(self.used_cards(self.deck), [])
        self.assertEqual(self.used_cards(self.second_deck), [self.card])

    def test_deprecating_and_restoring_a_card_affects_every_deck(self):
        for is_deprecated, expected in ((True, []), (False, [self.card])):
            with self.subTest(is_deprecated=is_deprecated):
                self.card.is_deprecated = is_deprecated
                self.card.save()
                for deck in (self.deck, self.second_deck):
                    self.assertEqual(self.used_cards(deck), expected)
                self.assertEqual(DeckCard.objects.count(), 2)

    def test_deleting_a_deck_keeps_its_cards(self):
        self.deck.delete()
        self.assertEqual(DeckCard.objects.get().deck, self.second_deck)
        self.assertTrue(Card.objects.filter(pk=self.card.pk).exists())

    def test_deleting_a_card_keeps_its_decks(self):
        self.card.delete()
        self.assertFalse(DeckCard.objects.exists())
        self.assertEqual(Deck.objects.count(), 2)

    def test_deleting_a_source_deck_keeps_the_imported_deck(self):
        imported = Deck.objects.create(
            author=self.other, owner=self.other, name="Imported", visibility="private",
            source_deck=self.deck,
        )
        imported.cards.add(self.card)
        self.deck.delete()
        imported.refresh_from_db()
        self.assertIsNone(imported.source_deck)
        self.assertEqual(imported.cards.get(), self.card)

    def test_deck_author_and_owner_cannot_be_deleted(self):
        user = get_user_model().objects.create(email="maker@example.com")
        deck = Deck.objects.create(author=user, owner=self.owner, name="Biology")
        for protected in (user, self.owner):
            with self.subTest(user=protected.email):
                with self.assertRaises(ProtectedError):
                    protected.delete()
                self.assertTrue(Deck.objects.filter(pk=deck.pk).exists())

    def test_deck_author_cannot_change_after_creation(self):
        self.deck.author = self.other
        with self.assertRaisesMessage(ValueError, "author_id cannot change"):
            self.deck.save()
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.author, self.owner)

    def test_database_rejects_invalid_rows(self):
        for constraint, create in (
            ("study_content_deck_owner_name_unique", lambda: Deck.objects.create(
                author=self.owner, owner=self.owner, name="GEOGRAPHY")),
            ("study_content_deck_valid_visibility", lambda: Deck.objects.create(
                author=self.owner, owner=self.owner, name="Biology", visibility="secret")),
            ("study_content_deck_published_has_no_source", lambda: Deck.objects.create(
                author=self.owner, owner=self.owner, name="Biology", source_deck=self.deck)),
            ("study_content_deckcard_unique", lambda: DeckCard.objects.create(
                deck=self.deck, card=self.card)),
        ):
            with self.subTest(constraint=constraint):
                with self.assertRaisesMessage(IntegrityError, constraint):
                    with transaction.atomic():
                        create()
