from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import ProtectedError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from study_content.models import Card, Deck, DeckCard


class DeckTestCase(TestCase):
    """Shared users, deck and request helpers for the deck tests."""

    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.owner = User.objects.create(email="owner@example.com")
        # Has no connection to the deck or any card.
        self.other = User.objects.create(email="other@example.com")
        self.author = User.objects.create(email="author@example.com")
        self.deck = self.publish_deck("Geography")
        self.card = self.make_card("First question")
        self.your_url = reverse("study_content:manage_decks")
        self.published_url = reverse("study_content:published_decks")
        self.deck_url = reverse("study_content:deck_detail", args=[self.deck.pk])
        self.client.force_login(self.staff)

    def make_card(self, question, **kwargs):
        return Card.objects.create(**{
            "created_by": self.author, "question": question, "answer": "A",
            "grading_type": "binary", "visibility": "published", **kwargs,
        })

    def publish_deck(self, name, **kwargs):
        return Deck.objects.create(**{
            "author": self.owner, "name": name, "visibility": "published", **kwargs,
        })

    def make_private(self):
        """Make the deck private, as decks can't change visibility on the site."""
        Deck.objects.filter(pk=self.deck.pk).update(
            visibility="private", owner=self.owner,
        )
        self.deck.refresh_from_db()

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

    def test_published_decks_shows_staff_every_published_deck_sorted_by_name(self):
        algebra = self.publish_deck("algebra")
        biology = self.publish_deck("Biology", author=self.other)
        Deck.objects.create(author=self.staff, owner=self.staff, name="Mine")
        response = self.client.get(self.published_url)
        self.assertEqual(
            list(response.context["decks"]), [algebra, biology, self.deck],
        )

    def test_non_staff_users_cannot_use_published_decks(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.published_url).status_code, 403)
        response = self.client.post(self.published_url, {"name": "History"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Deck.objects.get(), self.deck)

    def test_your_decks_shows_only_the_users_own_private_decks(self):
        self.make_private()
        Deck.objects.filter(pk=self.deck.pk).update(author=self.author)
        algebra = Deck.objects.create(
            author=self.owner, owner=self.owner, name="algebra",
        )
        staff_deck = Deck.objects.create(
            author=self.staff, owner=self.staff, name="Biology",
        )
        self.publish_deck("History")
        for user, expected in (
            (self.owner, [algebra, self.deck]), (self.staff, [staff_deck]),
            (self.author, []), (self.other, []),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(self.your_url)
                self.assertEqual(list(response.context["decks"]), expected)

    def test_private_deck_can_be_opened_only_by_its_owner(self):
        self.make_private()
        Deck.objects.filter(pk=self.deck.pk).update(author=self.author)
        for user, status_code in (
            (self.owner, 200), (self.staff, 404), (self.author, 404), (self.other, 404),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(
                    self.client.get(self.deck_url).status_code, status_code,
                )

    def test_staff_can_rename_a_published_deck(self):
        response = self.rename("  World Geography ")
        self.assertRedirects(response, self.deck_url)
        self.assertContains(response, "Deck Renamed")
        self.deck.refresh_from_db()
        self.assertEqual(
            (self.deck.name, self.deck.author, self.deck.owner),
            ("World Geography", self.owner, None),
        )

    def test_non_staff_author_can_view_but_not_edit_a_published_deck(self):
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
        self.assertContains(self.client.get(self.your_url), "(1 card)")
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

    def test_users_cannot_edit_another_users_private_deck(self):
        self.make_private()
        Deck.objects.filter(pk=self.deck.pk).update(author=self.author)
        for user in (self.staff, self.other, self.author):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assert_deck_unchanged_by_edits(404)

    def test_private_deck_does_not_hide_its_cards_from_published_cards(self):
        self.make_private()
        card = self.make_card("Private deck question")
        self.deck.cards.add(card)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("study_content:published_cards"))
        self.assertContains(response, "Private deck question")


class DeckCardPrivacyTests(DeckTestCase):
    def setUp(self):
        super().setUp()
        self.private = {
            user: self.make_card(
                f"Private to {user.email}", owner=user, visibility="private",
            ) for user in (self.staff, self.owner, self.other)
        }

    def test_private_cards_in_a_published_deck_are_shown_only_to_their_owner(self):
        # The pages never allow this, but the database does.
        self.deck.cards.add(self.card, self.private[self.owner])
        for user, expected in (
            (self.owner, [self.card, self.private[self.owner]]),
            (self.staff, [self.card]), (self.other, [self.card]),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(self.deck_url)
                self.assertEqual(list(response.context["used_cards"]), expected)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(self.published_url), "(1 card)")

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
        self.make_private()
        self.client.force_login(self.owner)
        self.assert_only_these_can_be_added(self.private[self.owner])


class DeckCardAdminTests(DeckTestCase):
    """The admin follows the same card rules as the deck page."""

    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(self.admin)
        self.retired = self.make_card("Retired", is_deprecated=True)
        self.owned = self.make_card("Owned", owner=self.owner, visibility="private")
        self.others = self.make_card("Other", owner=self.other, visibility="private")

    def form_data(self, *cards, saved=(), **kwargs):
        """Admin form data for a deck with these cards, ``saved`` ones first."""
        data = {
            "author": self.owner.pk, "owner": "", "name": "Biology",
            "visibility": "published",
            "deckcard_set-TOTAL_FORMS": len(saved) + len(cards),
            "deckcard_set-INITIAL_FORMS": len(saved), **kwargs,
        }
        for n, membership in enumerate(saved):
            data[f"deckcard_set-{n}-id"] = membership.pk
            data[f"deckcard_set-{n}-card"] = membership.card_id
        for n, card in enumerate(cards, len(saved)):
            data[f"deckcard_set-{n}-card"] = card.pk
        return data

    def test_admin_can_add_only_cards_the_deck_can_hold(self):
        published = "Choose an active published card."
        private = "Choose one of the deck owner&#x27;s active private cards."
        for visibility, owner, allowed, error in (
            ("published", None, self.card, published),
            ("private", self.owner, self.owned, private),
        ):
            deck = Deck.objects.create(
                author=self.owner, owner=owner, name="Existing", visibility=visibility,
            )
            fields = {
                "visibility": visibility, "owner": owner.pk if owner else "",
            }
            for url in (
                reverse("admin:study_content_deck_add"),
                reverse("admin:study_content_deck_change", args=[deck.pk]),
            ):
                for card in (self.card, self.retired, self.owned, self.others):
                    with self.subTest(url=url, visibility=visibility, card=card.question):
                        response = self.client.post(url, self.form_data(card, **fields))
                        saved = DeckCard.objects.filter(card=card)
                        self.assertEqual(saved.exists(), card == allowed)
                        if card != allowed:
                            self.assertContains(response, error)
                        saved.delete()
                Deck.objects.filter(name="Biology").exclude(pk=deck.pk).delete()

    def test_admin_can_save_a_deck_that_holds_a_deprecated_card(self):
        self.deck.cards.add(self.retired)
        url = reverse("admin:study_content_deck_change", args=[self.deck.pk])
        response = self.client.post(
            url, self.form_data(self.card, saved=self.deck.deckcard_set.all()),
        )
        self.assertRedirects(response, reverse("admin:study_content_deck_changelist"))
        self.assertCountEqual(self.deck.cards.all(), [self.retired, self.card])

    def test_admin_cannot_change_a_decks_visibility_or_owner(self):
        for private in (False, True):
            with self.subTest(private=private):
                if private:
                    self.make_private()
                before = (self.deck.visibility, self.deck.owner)
                url = reverse("admin:study_content_deck_change", args=[self.deck.pk])
                form = self.client.get(url).context["adminform"]
                self.assertLessEqual({"visibility", "owner"}, set(form.readonly_fields))
                self.client.post(url, self.form_data(
                    owner=self.other.pk,
                    visibility="published" if private else "private",
                ))
                self.deck.refresh_from_db()
                self.assertEqual(self.deck.name, "Biology")
                self.assertEqual((self.deck.visibility, self.deck.owner), before)


class DeckCreationDisplayAndRejectedRequestTests(DeckTestCase):
    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for url in (self.your_url, self.published_url, self.deck_url):
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_navigation_links_to_deck_pages(self):
        for user, shows_published in ((self.staff, True), (self.other, False)):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(reverse("home"))
                self.assertContains(response, f'href="{self.your_url}"')
                self.assertEqual(
                    f'href="{self.published_url}"' in response.content.decode(),
                    shows_published,
                )

    def test_deck_links_back_to_the_page_that_lists_it(self):
        for private, user, url in (
            (False, self.staff, self.published_url), (False, self.other, self.your_url),
            (True, self.owner, self.your_url),
        ):
            with self.subTest(private=private, user=user.email):
                if private:
                    self.make_private()
                self.client.force_login(user)
                self.assertContains(
                    self.client.get(self.deck_url), f'href="{url}">Back to',
                )

    def test_each_page_creates_its_own_kind_of_deck(self):
        for user, url, sent, note, visibility, owner in (
            (self.other, self.your_url, "published", "Your decks are private.",
             "private", self.other),
            (self.staff, self.your_url, "published", "Your decks are private.",
             "private", self.staff),
            (self.staff, self.published_url, "private", "This deck will be published.",
             "published", None),
        ):
            with self.subTest(user=user.email, url=url):
                self.client.force_login(user)
                self.assertContains(self.client.get(url), note)
                response = self.client.post(
                    url, {"name": "  History ", "visibility": sent}, follow=True,
                )
                self.assertRedirects(response, url)
                self.assertContains(response, "Deck Created")
                deck = Deck.objects.latest("pk")
                self.assertEqual(
                    (deck.name, deck.visibility, deck.author, deck.owner),
                    ("History", visibility, user, owner),
                )
                self.assertContains(
                    response, reverse("study_content:deck_detail", args=[deck.pk]),
                )

    def test_new_decks_are_private_by_default(self):
        self.assertEqual(Deck().visibility, "private")

    def test_deck_pages_do_not_show_owner_emails(self):
        for user, url in (
            (self.staff, self.published_url), (self.staff, self.deck_url),
            (self.other, self.deck_url),
        ):
            with self.subTest(user=user.email, url=url):
                self.client.force_login(user)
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
            (self.staff, self.published_url, []),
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
        self.make_private()
        Deck.objects.create(
            author=admin, owner=admin, name="Biology", visibility="private",
        )
        self.client.force_login(admin)
        response = self.client.get(
            reverse("admin:study_content_deck_changelist"),
            {"owner__id__exact": self.owner.pk},
        )
        self.assertEqual(list(response.context["cl"].queryset), [self.deck])

    def test_admin_can_set_and_change_a_decks_author(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        changelist = reverse("admin:study_content_deck_changelist")
        data = {
            "author": self.author.pk, "owner": self.owner.pk, "name": "Biology",
            "visibility": "private",
            "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
        }
        response = self.client.post(reverse("admin:study_content_deck_add"), data)
        self.assertRedirects(response, changelist)
        deck = Deck.objects.get(name="Biology")
        self.assertEqual((deck.author, deck.owner), (self.author, self.owner))

        url = reverse("admin:study_content_deck_change", args=[deck.pk])
        response = self.client.post(url, {**data, "author": self.other.pk})
        self.assertRedirects(response, changelist)
        deck.refresh_from_db()
        self.assertEqual((deck.author, deck.owner), (self.other, self.owner))

    def test_admin_requires_an_owner_only_for_a_private_deck(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        error = "A private deck needs an owner. A published deck cannot have one."
        for visibility, owner, error_shown in (
            ("published", self.owner.pk, True), ("private", "", True),
            ("published", "", False),
        ):
            with self.subTest(visibility=visibility, owner=owner):
                response = self.client.post(reverse("admin:study_content_deck_add"), {
                    "author": self.author.pk, "owner": owner, "name": "Biology",
                    "visibility": visibility,
                    "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
                }, follow=True)
                self.assertEqual(error in response.content.decode(), error_shown)
                self.assertEqual(
                    Deck.objects.filter(name="Biology").exists(), not error_shown,
                )

    def test_admin_can_view_a_deck_and_reports_duplicate_names(self):
        admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(admin)
        url = reverse("admin:study_content_deck_change", args=[self.deck.pk])
        self.assertContains(self.client.get(url), "Geography")
        Deck.objects.create(
            author=self.owner, owner=self.owner, name="Biology", visibility="private",
        )
        for visibility, owner, name, error in (
            ("published", "", "GEOGRAPHY",
             "A published deck with this name already exists."),
            ("private", self.owner.pk, "BIOLOGY",
             "This user already has a deck with this name."),
        ):
            with self.subTest(visibility=visibility):
                response = self.client.post(reverse("admin:study_content_deck_add"), {
                    "author": self.owner.pk, "owner": owner, "name": name,
                    "visibility": visibility,
                    "deckcard_set-TOTAL_FORMS": 0, "deckcard_set-INITIAL_FORMS": 0,
                })
                self.assertContains(response, error)


class DeckNameAndMembershipTests(DeckTestCase):
    def test_blank_name_is_rejected(self):
        response = self.client.post(self.published_url, {"name": "   "})
        self.assertContains(response, "This field is required.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_name_longer_than_100_characters_is_rejected(self):
        response = self.client.post(self.published_url, {"name": "x" * 101})
        self.assertContains(response, "at most 100 characters")
        self.assertEqual(Deck.objects.count(), 1)
        self.assertContains(self.rename("x" * 101), "at most 100 characters")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "Geography")

    def test_duplicate_published_name_is_rejected_regardless_of_case(self):
        response = self.client.post(self.published_url, {"name": "geography"})
        self.assertContains(response, "A published deck with this name already exists.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_duplicate_private_name_is_rejected_regardless_of_case(self):
        self.make_private()
        self.client.force_login(self.owner)
        response = self.client.post(self.your_url, {"name": "geography"})
        self.assertContains(response, "You already have a deck with this name.")
        self.assertEqual(Deck.objects.count(), 1)

    def test_published_and_private_decks_can_share_a_name(self):
        for user, url in (
            (self.owner, self.your_url), (self.staff, self.your_url),
            (self.staff, self.published_url),
        ):
            self.client.force_login(user)
            response = self.client.post(url, {"name": "History"}, follow=True)
            self.assertContains(response, "Deck Created")
        self.assertCountEqual(
            Deck.objects.filter(name="History").values_list("owner", flat=True),
            [self.staff.pk, self.owner.pk, None],
        )

    def test_deck_name_can_change_only_in_case(self):
        self.rename("GEOGRAPHY")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.name, "GEOGRAPHY")

    def test_renaming_to_a_blank_or_taken_name_is_rejected(self):
        self.publish_deck("History", author=self.other)
        Deck.objects.create(
            author=self.owner, owner=self.owner, name="Biology", visibility="private",
        )
        blank = "This field is required."
        for visibility, names in (
            ("published", (
                (" ", blank),
                ("history", "A published deck with this name already exists."),
            )),
            ("private", (
                (" ", blank),
                ("biology", "You already have a deck with this name."),
            )),
        ):
            if visibility == "private":
                self.make_private()
                self.client.force_login(self.owner)
            for name, error in names:
                with self.subTest(visibility=visibility, name=name):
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

    def test_card_deprecated_while_being_added_shows_an_error(self):
        # Simulates another request deprecating the card after the form check.
        with patch.object(Deck, "add_cards", side_effect=ValueError):
            response = self.post_cards("add", self.card)
        self.assertContains(response, "no longer available")
        self.assertNotContains(response, "Cards Added")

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

        self.assertContains(self.client.get(self.published_url), "(1 card)")
        self.card.is_deprecated = True
        self.card.save()
        self.assertNotContains(self.client.get(self.deck_url), "First question")
        self.assertContains(self.client.get(self.published_url), "(0 cards)")


class DeckDataIntegrityTests(DeckTestCase):
    """The deck rules documented in MODELS.md, independent of the pages."""

    def setUp(self):
        super().setUp()
        self.second_deck = self.publish_deck("History", author=self.other)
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
            author=self.owner, owner=self.other, name="Imported", visibility="private",
            source_deck=self.deck,
        )
        imported.cards.add(self.card)
        self.deck.delete()
        imported.refresh_from_db()
        self.assertIsNone(imported.source_deck)
        self.assertEqual(imported.cards.get(), self.card)

    def test_deck_author_and_owner_cannot_be_deleted(self):
        user = get_user_model().objects.create(email="maker@example.com")
        deck = Deck.objects.create(
            author=user, owner=self.owner, name="Biology", visibility="private",
        )
        for protected in (user, self.owner):
            with self.subTest(user=protected.email):
                with self.assertRaises(ProtectedError):
                    protected.delete()
                self.assertTrue(Deck.objects.filter(pk=deck.pk).exists())

    def test_author_visibility_and_owner_cannot_change_outside_the_admin(self):
        self.make_private()
        for field, value in (
            ("author", self.other), ("owner", self.other), ("visibility", "published"),
        ):
            with self.subTest(field=field):
                deck = Deck.objects.get(pk=self.deck.pk)
                setattr(deck, field, value)
                with self.assertRaisesMessage(ValueError, "cannot change"):
                    deck.save()
                self.assertEqual(
                    getattr(Deck.objects.get(pk=self.deck.pk), field),
                    getattr(self.deck, field),
                )

    def test_add_cards_adds_nothing_if_the_deck_cannot_hold_one(self):
        self.deck.cards.clear()
        second = self.make_card("Second question")
        private = self.make_card("Private", owner=self.owner, visibility="private")
        retired = self.make_card("Retired", is_deprecated=True)
        for card in (private, retired):
            with self.subTest(card=card.question):
                with self.assertRaisesMessage(ValueError, "can't hold"):
                    self.deck.add_cards([self.card, card])
                self.assertFalse(self.deck.cards.exists())
        self.deck.add_cards([self.card, second])
        self.deck.add_cards([self.card])
        self.assertCountEqual(self.deck.cards.all(), [self.card, second])

    def test_database_rejects_invalid_rows(self):
        Deck.objects.create(
            author=self.owner, owner=self.owner, name="Biology", visibility="private",
        )
        for constraint, create in (
            ("study_content_deck_owner_name_unique", lambda: Deck.objects.create(
                author=self.owner, owner=self.owner, name="BIOLOGY",
                visibility="private")),
            ("study_content_deck_published_name_unique", lambda: self.publish_deck(
                "GEOGRAPHY", author=self.other)),
            ("study_content_deck_only_private_has_owner", lambda: self.publish_deck(
                "Art", owner=self.owner)),
            ("study_content_deck_only_private_has_owner", lambda: Deck.objects.create(
                author=self.owner, name="Art", visibility="private")),
            # Also breaks study_content_deck_valid_visibility, which PostgreSQL
            # checks later.
            ("study_content_deck_only_private_has_owner", lambda: Deck.objects.create(
                author=self.owner, name="Art", visibility="secret")),
            ("study_content_deck_published_has_no_source", lambda: self.publish_deck(
                "Art", source_deck=self.deck)),
            ("study_content_deckcard_unique", lambda: DeckCard.objects.create(
                deck=self.deck, card=self.card)),
        ):
            with self.subTest(constraint=constraint):
                with self.assertRaisesMessage(IntegrityError, constraint):
                    with transaction.atomic():
                        create()


class PublishedDeckOwnerMigrationTests(TransactionTestCase):
    """Decks from before published decks lost their owner."""

    migrate_from = ("study_content", "0020_deck_owner_optional")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        self.OldDeck = executor.loader.project_state(
            [self.migrate_from],
        ).apps.get_model("study_content", "Deck")
        self.users = [
            get_user_model().objects.create(email=f"user{n}@example.com")
            for n in range(2)
        ]

    def tearDown(self):
        self.OldDeck.objects.all().delete()
        self.migrate_to_latest()

    def migrate_to_latest(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def make_deck(self, user, name, visibility="published"):
        self.OldDeck.objects.create(
            author_id=user.pk, owner_id=user.pk, name=name, visibility=visibility,
        )

    def test_only_published_decks_lose_their_owner(self):
        user = self.users[0]
        self.make_deck(user, "Published")
        self.make_deck(user, "Private", visibility="private")
        self.migrate_to_latest()
        self.assertCountEqual(
            Deck.objects.values_list("name", "author", "owner"),
            [("Published", user.pk, None), ("Private", user.pk, user.pk)],
        )

    def test_published_decks_sharing_a_name_stop_the_migration(self):
        for user, name in zip(self.users, ("Biology", "BIOLOGY")):
            self.make_deck(user, name)
            self.make_deck(user, "Private", visibility="private")
        with self.assertRaisesMessage(ValueError, "migrate again: biology"):
            self.migrate_to_latest()
        self.assertFalse(self.OldDeck.objects.filter(owner=None).exists())
