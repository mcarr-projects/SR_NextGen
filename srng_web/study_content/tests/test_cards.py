from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import F, ProtectedError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from study_content.models import Card, CardCoAuthor, Deck, Tag


class CardCreationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.creator = User.objects.create(email="creator@example.com")
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.client.force_login(self.creator)
        self.url = reverse("study_content:add_card")
        self.published_url = reverse("study_content:add_published_card")
        self.data = {
            "question": "What is the capital of Japan?",
            "answer": "Tokyo",
            "length": "short",
            "grading_type": "binary",
        }

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for url in (self.url, self.published_url):
            with self.subTest(url=url):
                login_url = f"{reverse('login')}?next={url}"
                self.assertRedirects(self.client.get(url), login_url)
                self.assertRedirects(self.client.post(url, self.data), login_url)
                self.assertFalse(Card.objects.exists())

    def test_signed_in_user_can_save_a_card(self):
        for user in (self.creator, self.staff):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertContains(
                    self.client.get(self.url), "Your cards are private.",
                )
                response = self.client.post(self.url, self.data, follow=True)
                self.assertRedirects(response, self.url)
                self.assertContains(response, "Card Created")
                card = Card.objects.get(created_by=user, owner=user)
                self.assertEqual(
                    (card.question, card.answer, card.length, card.grading_type),
                    ("What is the capital of Japan?", "Tokyo", "short", "binary"),
                )
                self.assertFalse(card.is_deprecated)
                self.assertEqual(card.visibility, "private")

    def test_staff_can_add_a_published_card(self):
        self.client.force_login(self.staff)
        self.assertContains(
            self.client.get(self.published_url), "This card will be published.",
        )
        response = self.client.post(
            self.published_url, {**self.data, "tag_names": "History"}, follow=True,
        )
        self.assertRedirects(response, self.published_url)
        self.assertContains(response, "Card Created")
        card = Card.objects.get()
        self.assertEqual(
            (card.visibility, card.created_by, card.owner), ("published", self.staff, None),
        )
        self.assertEqual(card.tags.get().name, "History")

    def test_non_staff_users_cannot_add_a_published_card(self):
        self.assertEqual(self.client.get(self.published_url).status_code, 403)
        response = self.client.post(self.published_url, self.data)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Card.objects.exists())

    def test_submitted_visibility_is_ignored(self):
        self.client.force_login(self.staff)
        for url, sent, saved in (
            (self.url, "published", "private"),
            (self.published_url, "private", "published"),
        ):
            with self.subTest(url=url):
                self.client.post(url, {**self.data, "visibility": sent})
                self.assertEqual(Card.objects.latest("pk").visibility, saved)

    def test_all_fields_are_saved_without_surrounding_whitespace(self):
        self.client.post(self.url, {
            "question": "  Q\n", "answer": "\n A ", "length": "long",
            "grading_type": "scaled", "grading_criteria": " C ",
            "llm_grading_info": " I ",
        })
        card = Card.objects.get()
        self.assertEqual(
            (card.question, card.answer, card.length, card.grading_type,
             card.grading_criteria, card.llm_grading_info),
            ("Q", "A", "long", "scaled", "C", "I"),
        )

    def test_optional_fields_can_be_left_out(self):
        self.client.post(self.url, self.data)
        card = Card.objects.get()
        self.assertEqual((card.grading_criteria, card.llm_grading_info), ("", ""))
        self.assertFalse(card.tags.exists())

    def test_missing_or_invalid_fields_are_rejected(self):
        required = "This field is required."
        invalid = "Select a valid choice."
        omitted = object()
        for field, value, error in (
            ("question", omitted, required), ("question", "", required),
            ("question", " \n ", required),
            ("answer", omitted, required), ("answer", "", required),
            ("answer", " \n ", required),
            ("length", omitted, required), ("length", "", required),
            ("length", "huge", invalid),
            ("grading_type", omitted, required), ("grading_type", "", required),
            ("grading_type", "vibes", invalid),
        ):
            data = {**self.data, field: value}
            if value is omitted:
                del data[field]
            with self.subTest(
                field=field, value="omitted" if value is omitted else value,
            ):
                response = self.client.post(self.url, data)
                self.assertContains(response, error, count=1)
                self.assertEqual(list(response.context["form"].errors), [field])
                self.assertFalse(Card.objects.exists())

    def test_rejected_card_keeps_what_was_typed(self):
        typed = {
            "question": "Typed question", "answer": "Typed answer",
            "length": "long", "grading_criteria": "Typed criteria",
            "llm_grading_info": "Typed info", "tag_names": "typed, tags",
        }
        response = self.client.post(self.url, {**typed, "grading_type": "vibes"})
        for name in ("question", "answer", "grading_criteria", "llm_grading_info"):
            with self.subTest(field=name):
                self.assertContains(response, f"{typed[name]}</textarea>")
        self.assertContains(response, '<option value="long" selected>')
        self.assertContains(response, 'value="typed, tags"')

        response = self.client.post(
            self.url, {**typed, "answer": "", "grading_type": "scaled"},
        )
        self.assertContains(response, '<option value="scaled" selected>')

    def test_undisplayed_fields_cannot_be_set_by_the_request(self):
        other = get_user_model().objects.create(email="other@example.com")
        existing = Card.objects.create(
            created_by=other, owner=other, question="Q", answer="A", grading_type="binary",
        )
        self.client.post(self.url, {
            **self.data, "created_by": other.pk, "owner": other.pk, "is_deprecated": "on",
            "parent_card": existing.pk, "previous_revision": existing.pk,
        })
        card = Card.objects.exclude(pk=existing.pk).get()
        self.assertEqual((card.created_by, card.owner), (self.creator, self.creator))
        self.assertFalse(card.is_deprecated)
        self.assertIsNone(card.parent_card)
        self.assertIsNone(card.previous_revision)


class CardBrowserTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create(email="owner@example.com")
        # Wrote cards but owns none.
        self.creator = User.objects.create(email="creator@example.com")
        self.other = User.objects.create(email="other@example.com")
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.first = self.make_card("First question")
        self.second = self.make_card("Second question", created_by=self.other)
        self.url = reverse("study_content:card_browse")
        self.published_url = reverse("study_content:published_cards")
        self.client.force_login(self.owner)

    def make_card(self, question, **kwargs):
        """A private card, or a published one with no owner."""
        published = kwargs.get("visibility") == "published"
        return Card.objects.create(**{
            "created_by": self.creator, "owner": None if published else self.owner,
            "question": question, "answer": "A", "grading_type": "binary",
            "visibility": "private", **kwargs,
        })

    def browse(self, *tags):
        return self.client.get(self.url, {"tag": tags})

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        for url in (self.url, self.published_url):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), f"{reverse('login')}?next={url}",
                )

    def test_navigation_and_pages_link_to_card_pages(self):
        for user, shows_published in ((self.owner, False), (self.staff, True)):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(reverse("home"))
                self.assertContains(response, self.url)
                self.assertEqual(
                    self.published_url in response.content.decode(), shows_published,
                )
        for url, name in (
            (self.url, "add_card"), (self.published_url, "add_published_card"),
        ):
            with self.subTest(url=url):
                self.assertContains(
                    self.client.get(url), f'href="{reverse(f"study_content:{name}")}"',
                )

    def test_your_cards_shows_only_the_users_own_private_cards(self):
        retired = self.make_card("Retired question", is_deprecated=True)
        staff_card = self.make_card("Staff question", owner=self.staff)
        self.make_card("Published question", visibility="published", created_by=self.owner)
        for user, expected in (
            (self.owner, [self.first, self.second, retired]),
            (self.staff, [staff_card]), (self.creator, []),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.client.get(self.url, {"show_deprecated": "1"})
                self.assertEqual(list(response.context["cards"]), expected)

    def test_published_cards_shows_staff_every_published_card(self):
        self.client.force_login(self.staff)
        self.make_card("Staff question", owner=self.staff)
        first = self.make_card("First published", visibility="published")
        second = self.make_card(
            "Second published", visibility="published", created_by=self.other,
        )
        retired = self.make_card(
            "Retired", visibility="published", is_deprecated=True,
        )
        response = self.client.get(self.published_url)
        self.assertEqual(list(response.context["cards"]), [first, second])
        self.assertContains(response, "Visibility: Published")
        response = self.client.get(self.published_url, {"show_deprecated": "1"})
        self.assertEqual(list(response.context["cards"]), [first, second, retired])

    def test_non_staff_users_cannot_open_published_cards(self):
        self.make_card("Published question", visibility="published")
        response = self.client.get(self.published_url)
        self.assertEqual(response.status_code, 403)

    def test_creator_emails_are_not_shown(self):
        self.make_card("Published question", visibility="published")
        for user, url, question in (
            (self.owner, self.url, "First question"),
            (self.staff, self.published_url, "Published question"),
        ):
            with self.subTest(url=url):
                self.client.force_login(user)
                response = self.client.get(url)
                self.assertContains(response, question)
                self.assertNotContains(response, self.creator.email)

    def test_page_includes_each_cards_details(self):
        card = self.make_card(
            "Detailed question", answer="Detailed answer", length="medium",
            grading_type="scaled", grading_criteria="Detailed criteria",
            llm_grading_info="Detailed info",
        )
        card.tags.add(Tag.objects.create(name="History"))
        html = self.browse("History").content.decode()
        # The hidden block that the browser script copies into the side panel.
        self.assertEqual(html.count("<template>"), 1)
        details = html.split("<template>")[1].split("</template>")[0]
        for text in (
            "Detailed question", "Detailed answer", "Medium", "Scaled",
            "Detailed criteria", "Detailed info", "History", f"ID: {card.pk}",
            "Visibility: Private",
        ):
            with self.subTest(text=text):
                self.assertIn(text, details)

    def test_selected_tags_must_all_match(self):
        history, japan = (Tag.objects.create(name=n) for n in ("History", "Japan"))
        self.first.tags.add(history, japan)
        self.second.tags.add(history)
        self.make_card("Untagged question")
        self.make_card("Other tag question").tags.add(japan)
        self.assertEqual(
            list(self.browse("History").context["cards"]), [self.first, self.second],
        )
        self.assertEqual(
            list(self.browse("History", "Japan").context["cards"]), [self.first],
        )

    def test_tag_filter_ignores_case_and_spacing(self):
        tag = Tag.objects.create(name="World History")
        self.first.tags.add(tag)
        for name in (
            "World History", "world history", "WORLD HISTORY", " world   history ",
        ):
            with self.subTest(name=name):
                response = self.browse(name)
                self.assertEqual(list(response.context["cards"]), [self.first])
                self.assertEqual(response.context["selected_tags"], ["World History"])

    def test_tag_requested_in_two_cases_is_selected_once(self):
        self.first.tags.add(Tag.objects.create(name="History"))
        response = self.browse("history", "HISTORY")
        self.assertEqual(list(response.context["cards"]), [self.first])
        self.assertEqual(response.context["selected_tags"], ["History"])

    def test_unknown_tag_matches_no_cards(self):
        self.first.tags.add(Tag.objects.create(name="History"))
        for tags in (["Nonexistent"], ["History", "Nonexistent"]):
            with self.subTest(tags=tags):
                response = self.browse(*tags)
                self.assertEqual(list(response.context["cards"]), [])
                self.assertContains(response, "No matching cards.")
                self.assertEqual(response.context["selected_tags"], tags)

    def test_tag_choices_are_sorted_by_name(self):
        for name in ("Japan", "Art", "History"):
            self.first.tags.add(Tag.objects.create(name=name))
        self.second.tags.add(Tag.objects.get(name="Art"))
        self.assertEqual(
            [tag.name for tag in self.browse().context["tags"]],
            ["Art", "History", "Japan"],
        )

    def test_tag_choices_come_only_from_the_cards_on_the_page(self):
        for name, kwargs in (
            ("MINE", {}), ("RETIRED", {"is_deprecated": True}),
            ("STAFF", {"owner": self.staff}), ("PUBLISHED", {"visibility": "published"}),
        ):
            self.make_card(name, **kwargs).tags.add(Tag.objects.create(name=name))
        Tag.objects.create(name="Unused")
        self.make_card("Withdrawn", visibility="published", is_deprecated=True).tags.add(
            Tag.objects.create(name="WITHDRAWN"),
        )
        for user, url, extra, choices in (
            (self.owner, self.url, {}, ["MINE"]),
            (self.owner, self.url, {"show_deprecated": "1"}, ["MINE", "RETIRED"]),
            (self.staff, self.url, {}, ["STAFF"]),
            (self.staff, self.published_url, {}, ["PUBLISHED"]),
            (self.staff, self.published_url, {"show_deprecated": "1"},
             ["PUBLISHED", "WITHDRAWN"]),
        ):
            with self.subTest(user=user.email, url=url, extra=extra):
                self.client.force_login(user)
                response = self.client.get(url, extra)
                self.assertEqual(
                    [tag.name for tag in response.context["tags"]], choices,
                )

    def test_requesting_a_tag_from_another_page_does_not_reveal_it(self):
        private = self.make_card("Secret question")
        private.tags.add(Tag.objects.create(name="SECRET"))
        for user, url, selected, cards in (
            (self.owner, self.url, "SECRET", [private]),
            # The typed spelling, as for a tag that doesn't exist.
            (self.staff, self.url, "Secret", []),
            (self.staff, self.published_url, "Secret", []),
            (self.creator, self.url, "Secret", []),
        ):
            with self.subTest(user=user.email, url=url):
                self.client.force_login(user)
                response = self.client.get(url, {"tag": "secret"})
                self.assertEqual(response.context["selected_tags"], [selected])
                self.assertEqual(list(response.context["cards"]), cards)


class CardDeprecationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create(email="owner@example.com")
        # Wrote the card but no longer owns it.
        self.creator = User.objects.create(email="creator@example.com")
        self.other = User.objects.create(email="other@example.com")
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.card = self.make_card("Old question")
        self.url = reverse("study_content:deprecate_card", args=[self.card.pk])
        self.browse_url = reverse("study_content:card_browse")
        self.published_url = reverse("study_content:published_cards")
        self.client.force_login(self.owner)

    def make_card(self, question, **kwargs):
        return Card.objects.create(**{
            "created_by": self.creator, "owner": self.owner, "question": question,
            "answer": "A", "grading_type": "binary", "visibility": "private", **kwargs,
        })

    def publish(self):
        """Make the card published, as cards can't change visibility in the app."""
        Card.objects.filter(pk=self.card.pk).update(visibility="published", owner=None)

    def assert_deprecated(self, expected):
        self.card.refresh_from_db()
        self.assertEqual(self.card.is_deprecated, expected)

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        login_url = f"{reverse('login')}?next={self.url}"
        for visibility, owner, is_deprecated in (
            ("private", self.owner, False), ("published", None, False),
            ("published", None, True),
        ):
            with self.subTest(visibility=visibility, is_deprecated=is_deprecated):
                Card.objects.update(
                    visibility=visibility, owner=owner, is_deprecated=is_deprecated,
                )
                self.assertRedirects(self.client.get(self.url), login_url)
                self.assertRedirects(self.client.post(self.url), login_url)
                self.assert_deprecated(is_deprecated)

    def test_get_asks_for_confirmation_without_deprecating(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Old question")
        self.assertContains(response, "Deprecate this card?")
        self.assertContains(response, f'href="{self.browse_url}">Back to cards')
        self.assertContains(
            response, '<button type="submit">Deprecate Card</button>', html=True,
        )
        self.assert_deprecated(False)

    def test_owner_can_deprecate_and_card_is_kept(self):
        response = self.client.post(self.url, follow=True)
        self.assertRedirects(response, self.browse_url)
        self.assertContains(response, "Card Deprecated")
        self.assertNotContains(response, "Old question")
        self.assert_deprecated(True)
        self.assertEqual(self.card.question, "Old question")

    def deprecate_with_tag_and_deck(self):
        """Deprecate the card and return its state, including its links."""
        self.card.tags.add(Tag.objects.create(name="History"))
        Deck.objects.create(
            author=self.owner, owner=self.owner, name="Deck",
        ).cards.add(self.card)
        self.client.post(self.url)
        state = self.card_state()
        self.assertTrue(state[0]["is_deprecated"])
        self.assertEqual((len(state[1]), len(state[2])), (1, 1))
        return state

    def card_state(self):
        return (
            Card.objects.values().get(),
            list(self.card.tags.values_list("name", flat=True)),
            list(self.card.decks.values_list("name", flat=True)),
        )

    def test_get_for_a_deprecated_card_offers_no_button(self):
        before = self.deprecate_with_tag_and_deck()
        response = self.client.get(self.url)
        self.assertContains(response, "This card is already deprecated.")
        self.assertNotContains(response, "<form")
        self.assertNotContains(response, "<button")
        self.assertEqual(self.card_state(), before)

    def test_post_for_a_deprecated_card_changes_nothing(self):
        before = self.deprecate_with_tag_and_deck()
        self.assertRedirects(self.client.post(self.url), self.browse_url)
        self.assertEqual(self.card_state(), before)

    def test_staff_can_deprecate_another_users_published_card(self):
        self.publish()
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(self.published_url), self.url)
        response = self.client.get(self.url)
        self.assertContains(response, "Old question")
        self.assertContains(response, f'href="{self.published_url}">Back to cards')
        self.assertRedirects(self.client.post(self.url), self.published_url)
        self.assert_deprecated(True)

    def test_non_staff_users_cannot_deprecate_a_published_card(self):
        self.publish()
        for user in (self.other, self.creator):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.url).status_code, 403)
                self.assertEqual(self.client.post(self.url).status_code, 403)
                self.assert_deprecated(False)

    def test_another_users_private_card_is_not_found(self):
        for user in (self.staff, self.other, self.creator):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.url).status_code, 404)
                self.assertEqual(self.client.post(self.url).status_code, 404)
                self.assert_deprecated(False)

    def test_deprecated_published_card_is_not_found_by_other_users(self):
        Card.objects.update(visibility="published", owner=None, is_deprecated=True)
        for user, status_code in (
            (self.staff, 200), (self.other, 404), (self.creator, 404),
        ):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(self.client.get(self.url).status_code, status_code)

    def test_unknown_card_is_not_found(self):
        url = reverse("study_content:deprecate_card", args=[self.card.pk + 1])
        self.assertEqual(self.client.get(url).status_code, 404)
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
        self.make_card("Untagged retired question", is_deprecated=True)
        response = self.client.get(self.browse_url, {"tag": "History"})
        self.assertEqual(list(response.context["cards"]), [])
        response = self.client.get(
            self.browse_url, {"tag": "History", "show_deprecated": "1"},
        )
        self.assertEqual(list(response.context["cards"]), [old])

    def test_link_is_shown_to_the_owner(self):
        self.assertContains(self.client.get(self.browse_url), self.url)

    def test_link_is_hidden_on_deprecated_cards(self):
        for user, url, visibility, owner in (
            (self.owner, self.browse_url, "private", self.owner),
            (self.staff, self.published_url, "published", None),
        ):
            with self.subTest(user=user.email):
                Card.objects.update(
                    visibility=visibility, owner=owner, is_deprecated=True,
                )
                self.client.force_login(user)
                response = self.client.get(url, {"show_deprecated": "1"})
                self.assertContains(response, "Old question")
                self.assertNotContains(response, self.url)


class CardHtmlEscapingTests(TestCase):
    """Cards may contain HTML code examples, which must display literally."""

    def test_html_like_card_text_is_escaped(self):
        creator = get_user_model().objects.create(email="creator@example.com")
        self.client.force_login(creator)
        text_fields = ("question", "answer", "grading_criteria", "llm_grading_info")
        card = Card.objects.create(
            created_by=creator, owner=creator, grading_type="binary", visibility="private",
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


class CardAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(email="admin@example.com")
        self.client.force_login(self.admin)
        self.data = {
            "created_by": self.admin.pk,
            "owner": self.admin.pk,
            "question": "New question",
            "answer": "New answer",
            "grading_criteria": "New criteria",
            "llm_grading_info": "New info",
            "length": "short",
            "grading_type": "binary",
            "visibility": "private",
        }

    def test_existing_card_content_is_locked_but_other_fields_save(self):
        card = Card.objects.create(
            created_by=self.admin, owner=self.admin, question="Q", answer="A", grading_criteria="C",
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

        self.client.post(url, {**self.data, "tags": [tag.pk]})
        card.refresh_from_db()
        self.assertFalse(card.is_deprecated)

    def test_length_of_an_existing_card_can_be_changed(self):
        card = Card.objects.create(
            created_by=self.admin, owner=self.admin, question="Q", answer="A",
            grading_type="binary",
        )
        url = reverse("admin:study_content_card_change", args=[card.pk])
        response = self.client.post(url, {**self.data, "length": "long"})
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card.refresh_from_db()
        self.assertEqual(card.length, "long")

    def test_creator_of_an_existing_card_cannot_be_changed(self):
        card = Card.objects.create(
            created_by=self.admin, owner=self.admin, question="Q", answer="A",
            grading_type="binary",
        )
        other = get_user_model().objects.create(email="other@example.com")
        url = reverse("admin:study_content_card_change", args=[card.pk])
        form = self.client.get(url).context["adminform"]
        self.assertIn("created_by", form.readonly_fields)
        self.assertNotIn("created_by", form.form.fields)
        response = self.client.post(url, {**self.data, "created_by": other.pk})
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card.refresh_from_db()
        self.assertEqual(card.created_by, self.admin)

    def test_co_authors_are_shown_but_cannot_be_changed(self):
        card = Card.objects.create(
            created_by=self.admin, owner=self.admin, question="Q", answer="A",
            grading_type="binary",
        )
        editor = get_user_model().objects.create(email="editor@example.com")
        card.co_authors.add(editor)
        url = reverse("admin:study_content_card_change", args=[card.pk])
        response = self.client.get(url)
        self.assertContains(response, '<div class="readonly">editor@example.com</div>')
        self.assertNotIn("co_authors", response.context["adminform"].form.fields)
        response = self.client.post(url, {**self.data, "co_authors": [self.admin.pk]})
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        self.assertEqual(card.co_authors.get(), editor)

    def test_visibility_and_origin_are_shown_but_cannot_be_changed(self):
        source, card = (
            Card.objects.create(
                created_by=self.admin, question=question, answer="A",
                grading_type="binary", visibility="published",
            ) for question in ("Source", "Card")
        )
        url = reverse("admin:study_content_card_change", args=[card.pk])
        form = self.client.get(url).context["adminform"]
        names = ("visibility", "parent_card", "previous_revision")
        for name in names:
            with self.subTest(field=name):
                self.assertIn(name, form.readonly_fields)
                self.assertNotIn(name, form.form.fields)
        response = self.client.post(url, {
            **self.data, "visibility": "private",
            "parent_card": source.pk, "previous_revision": source.pk,
        })
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        self.assertEqual(
            Card.objects.values_list(*names).get(pk=card.pk), ("published", None, None),
        )

    def test_owner_of_an_existing_card_cannot_be_changed(self):
        owner = get_user_model().objects.create(email="owner@example.com")
        for visibility, saved in (("private", owner), ("published", None)):
            with self.subTest(visibility=visibility):
                card = Card.objects.create(
                    created_by=owner, owner=saved, question="Q", answer="A",
                    grading_type="binary", visibility=visibility,
                )
                url = reverse("admin:study_content_card_change", args=[card.pk])
                form = self.client.get(url).context["adminform"]
                self.assertIn("owner", form.readonly_fields)
                self.assertNotIn("owner", form.form.fields)
                response = self.client.post(url, {**self.data, "owner": self.admin.pk})
                self.assertRedirects(
                    response, reverse("admin:study_content_card_changelist"),
                )
                card.refresh_from_db()
                self.assertEqual(card.owner, saved)

    def test_cards_can_be_filtered_by_owner_visibility_and_deprecation(self):
        owner = get_user_model().objects.create(email="owner@example.com")

        def make_card(**kwargs):
            return Card.objects.create(**{
                "created_by": self.admin, "owner": self.admin, "question": "Q",
                "answer": "A", "grading_type": "binary", "visibility": "private",
                **kwargs,
            })

        make_card()
        url = reverse("admin:study_content_card_changelist")
        for query, card in (
            ({"owner__id__exact": owner.pk}, make_card(owner=owner)),
            ({"visibility__exact": "published"},
             make_card(visibility="published", owner=None)),
            ({"is_deprecated__exact": "1"}, make_card(is_deprecated=True)),
        ):
            with self.subTest(query=query):
                response = self.client.get(url, query)
                self.assertEqual(list(response.context["cl"].queryset), [card])

    def test_admin_shows_other_users_private_cards(self):
        owner = get_user_model().objects.create(email="owner@example.com")
        card = Card.objects.create(
            created_by=owner, owner=owner, question="Secret question", answer="A",
            grading_type="binary", visibility="private",
        )
        for url in (
            reverse("admin:study_content_card_changelist"),
            reverse("admin:study_content_card_change", args=[card.pk]),
        ):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), "Secret question")

    def test_published_card_is_added_without_an_owner(self):
        url = reverse("admin:study_content_card_add")
        error = "A private card needs an owner. A published card cannot have one."
        for visibility, owner in (("published", self.admin.pk), ("private", "")):
            with self.subTest(visibility=visibility):
                response = self.client.post(
                    url, {**self.data, "visibility": visibility, "owner": owner},
                )
                self.assertContains(response, error)
                self.assertFalse(Card.objects.exists())
        response = self.client.post(
            url, {**self.data, "visibility": "published", "owner": ""},
        )
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card = Card.objects.get()
        self.assertEqual((card.visibility, card.owner), ("published", None))

    def test_new_card_can_still_be_added(self):
        other = get_user_model().objects.create(email="other@example.com")
        owner = get_user_model().objects.create(email="owner@example.com")
        tag = Tag.objects.create(name="History")
        response = self.client.post(reverse("admin:study_content_card_add"), {
            **self.data, "created_by": other.pk, "owner": owner.pk, "length": "long",
            "grading_type": "scaled", "tags": [tag.pk],
        })
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card = Card.objects.get()
        self.assertEqual(card.visibility, "private")
        self.assertEqual(
            (card.created_by, card.owner, card.question, card.answer, card.length,
             card.grading_type, card.grading_criteria, card.llm_grading_info),
            (self.admin, owner, "New question", "New answer", "long", "scaled",
             "New criteria", "New info"),
        )
        self.assertEqual(list(card.tags.all()), [tag])

    def test_cards_can_be_deleted_keeping_their_decks_and_tags(self):
        changelist = reverse("admin:study_content_card_changelist")
        deck = Deck.objects.create(
            author=self.admin, name="Deck", visibility="published",
        )
        tag = Tag.objects.create(name="History")
        kept, single, *selected = (
            Card.objects.create(
                created_by=self.admin, owner=self.admin, question=f"Q{n}",
                answer="A", grading_type="binary",
            ) for n in range(4)
        )
        deck.cards.set([kept, single, *selected])
        tag.cards.set([kept, single, *selected])

        url = reverse("admin:study_content_card_delete", args=[single.pk])
        self.assertRedirects(self.client.post(url, {"post": "yes"}), changelist)
        self.assertCountEqual(Card.objects.all(), [kept, *selected])

        response = self.client.post(changelist, {
            "action": "delete_selected", "post": "yes",
            "_selected_action": [card.pk for card in selected],
        })
        self.assertRedirects(response, changelist)
        self.assertEqual(Card.objects.get(), kept)

        # Fetching both again also shows that neither was deleted.
        self.assertEqual(Deck.objects.get().cards.get(), kept)
        self.assertEqual(Tag.objects.get().cards.get(), kept)

    def test_deletion_is_blocked_while_other_cards_need_the_card(self):
        def make_card(question, **kwargs):
            return Card.objects.create(
                created_by=self.admin, owner=self.admin, question=question, answer="A",
                grading_type="binary", **kwargs,
            )

        published = make_card("Published")
        old = make_card("Old copy", visibility="private", parent_card=published)
        new = make_card(
            "New copy", visibility="private", parent_card=published,
            previous_revision=old,
        )
        for card, needed_by in ((published, old), (old, new)):
            with self.subTest(card=card.question):
                response = self.client.post(
                    reverse("admin:study_content_card_delete", args=[card.pk]),
                    {"post": "yes"},
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    needed_by.question, "".join(response.context["protected"]),
                )
                self.assertEqual(Card.objects.count(), 3)

        changelist = reverse("admin:study_content_card_changelist")
        response = self.client.post(changelist, {
            "action": "delete_selected", "post": "yes",
            "_selected_action": [old.pk, new.pk],
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(new.question, "".join(response.context["protected"]))
        self.assertEqual(Card.objects.count(), 3)

    def test_deleting_a_card_requires_admin_permission(self):
        card = Card.objects.create(
            created_by=self.admin, owner=self.admin, question="Q", answer="A",
            grading_type="binary",
        )
        url = reverse("admin:study_content_card_delete", args=[card.pk])
        user = get_user_model().objects.create(email="user@example.com")
        self.client.force_login(user)
        self.assertRedirects(
            self.client.post(url, {"post": "yes"}),
            f"{reverse('admin:login')}?next={url}",
        )
        user.is_staff = True
        user.save()
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        self.assertTrue(Card.objects.filter(pk=card.pk).exists())

        user.user_permissions.add(Permission.objects.get(codename="delete_card"))
        self.client.post(url, {"post": "yes"})
        self.assertFalse(Card.objects.exists())


class CardDataIntegrityTests(TestCase):
    """The card rules documented in MODELS.md, independent of the pages."""

    def setUp(self):
        self.creator = get_user_model().objects.create(email="creator@example.com")
        self.tag = Tag.objects.create(name="History")
        self.card = self.make_card()
        self.card.tags.add(self.tag)

    def make_card(self, **kwargs):
        fields = {
            "created_by": self.creator, "question": "Q", "answer": "A",
            "grading_type": "binary", "visibility": "published", **kwargs,
        }
        if fields["visibility"] == "private":
            fields.setdefault("owner", self.creator)
        return Card.objects.create(**fields)

    def make_staff(self):
        return get_user_model().objects.create(email="staff@example.com", is_staff=True)

    def test_deprecation_keeps_tags(self):
        self.client.force_login(self.make_staff())
        self.client.post(reverse("study_content:deprecate_card", args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_deprecated)
        self.assertEqual(list(self.card.tags.all()), [self.tag])

    def test_card_creator_and_owner_cannot_be_deleted(self):
        owner = get_user_model().objects.create(email="owner@example.com")
        card = self.make_card(owner=owner, visibility="private")
        self.card.delete()
        for user in (self.creator, owner):
            with self.subTest(user=user.email):
                with self.assertRaises(ProtectedError):
                    user.delete()
                self.assertEqual(Card.objects.get(), card)

    def test_card_can_credit_co_authors(self):
        editors = [
            get_user_model().objects.create(email=f"editor{n}@example.com")
            for n in range(2)
        ]
        self.card.co_authors.add(*editors)
        self.card.refresh_from_db()
        self.assertEqual(self.card.created_by, self.creator)
        self.assertCountEqual(self.card.co_authors.all(), editors)

    def test_co_author_cannot_be_deleted(self):
        editor = get_user_model().objects.create(email="editor@example.com")
        self.card.co_authors.add(editor)
        with self.assertRaises(ProtectedError):
            editor.delete()
        self.assertEqual(self.card.co_authors.get(), editor)

    def test_deleting_a_card_keeps_its_co_authors(self):
        editor = get_user_model().objects.create(email="editor@example.com")
        self.card.co_authors.add(editor)
        self.card.delete()
        self.assertFalse(CardCoAuthor.objects.exists())
        self.assertTrue(get_user_model().objects.filter(pk=editor.pk).exists())

    def test_deleting_a_tag_keeps_its_cards(self):
        self.tag.delete()
        self.assertEqual(Card.objects.get(), self.card)
        self.assertFalse(self.card.tags.exists())

    def test_new_cards_are_private(self):
        card = Card.objects.create(
            created_by=self.creator, owner=self.creator, question="Q", answer="A",
            grading_type="binary",
        )
        self.assertEqual(card.visibility, "private")

    def test_visibility_cannot_change_after_creation(self):
        for saved, changed in (("private", "published"), ("published", "private")):
            with self.subTest(saved=saved):
                card = self.make_card(visibility=saved)
                card.visibility = changed
                with self.assertRaisesMessage(ValueError, "visibility cannot change"):
                    card.save()
                card.refresh_from_db()
                self.assertEqual(card.visibility, saved)

    def test_new_cards_have_no_origin_or_history(self):
        self.assertIsNone(self.card.parent_card)
        self.assertIsNone(self.card.previous_revision)

    def test_private_copy_keeps_its_parent_and_revision_links(self):
        old = self.make_card(visibility="private", parent_card=self.card)
        new = self.make_card(
            visibility="private", parent_card=self.card, previous_revision=old,
        )
        self.assertCountEqual(self.card.private_copies.all(), [old, new])
        self.assertEqual(old.next_revision, new)

    def test_deprecating_a_published_card_leaves_its_copies_unchanged(self):
        copy = self.make_card(visibility="private", parent_card=self.card)
        before = Card.objects.values().get(pk=copy.pk)
        self.client.force_login(self.make_staff())
        self.client.post(reverse("study_content:deprecate_card", args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_deprecated)
        self.assertEqual(Card.objects.values().get(pk=copy.pk), before)

    def test_published_card_with_copies_cannot_be_deleted(self):
        self.make_card(visibility="private", parent_card=self.card)
        with self.assertRaises(ProtectedError):
            self.card.delete()
        self.assertEqual(Card.objects.count(), 2)

    def test_revisions_can_only_be_deleted_newest_first(self):
        first = self.make_card()
        second = self.make_card(previous_revision=first)
        history = Card.objects.filter(pk__in=[first.pk, second.pk])
        for delete in (first.delete, history.delete):
            with self.assertRaises(ProtectedError):
                delete()
            self.assertEqual(Card.objects.count(), 3)
        second.delete()
        first.delete()
        self.assertEqual(Card.objects.get(), self.card)

    def test_creator_and_origin_cannot_change_after_creation(self):
        published, old, other = (self.make_card() for _ in range(3))
        user = get_user_model().objects.create(email="other@example.com")
        linked = self.make_card(
            visibility="private", parent_card=published, previous_revision=old,
        )
        unlinked = self.make_card(visibility="private")
        for card, field, value in (
            (linked, "created_by", user),
            (linked, "parent_card", other), (linked, "parent_card", None),
            (linked, "previous_revision", other), (linked, "previous_revision", None),
            (unlinked, "parent_card", other), (unlinked, "previous_revision", other),
        ):
            with self.subTest(linked=card == linked, field=field, value=value):
                changed = Card.objects.get(pk=card.pk)
                setattr(changed, field, value)
                with self.assertRaisesMessage(ValueError, f"{field}_id cannot change"):
                    changed.save()
                self.assertEqual(
                    getattr(Card.objects.get(pk=card.pk), field), getattr(card, field),
                )

    def test_other_fields_of_a_linked_card_can_change(self):
        card = self.make_card(
            visibility="private", parent_card=self.card, previous_revision=self.card,
        )
        card.owner = get_user_model().objects.create(email="new@example.com")
        card.is_deprecated = True
        card.save()
        card.refresh_from_db()
        self.assertEqual((card.owner.email, card.is_deprecated), ("new@example.com", True))

    def test_database_rejects_invalid_rows(self):
        CardTag = Card.tags.through
        replaced = self.make_card()
        self.make_card(previous_revision=replaced)
        self.card.co_authors.add(self.creator)
        for constraint, create in (
            ("study_content_card_valid_length",
             lambda: self.make_card(length="huge")),
            ("study_content_card_valid_grading_type",
             lambda: self.make_card(grading_type="vibes")),
            ("study_content_card_tags_card_id_tag_id",
             lambda: CardTag.objects.create(card=self.card, tag=self.tag)),
            ("study_content_cardcoauthor_unique",
             lambda: CardCoAuthor.objects.create(card=self.card, user=self.creator)),
            # Also breaks study_content_card_valid_visibility, which PostgreSQL
            # checks later.
            ("study_content_card_only_private_has_owner",
             lambda: self.make_card(visibility="secret")),
            ("study_content_card_published_has_no_parent",
             lambda: self.make_card(
                 visibility="published", parent_card=self.card)),
            ("study_content_card_only_private_has_owner",
             lambda: self.make_card(owner=self.creator)),
            ("study_content_card_only_private_has_owner",
             lambda: self.make_card(visibility="private", owner=None)),
            ("study_content_card_not_own_revision",
             lambda: Card.objects.filter(pk=self.card.pk).update(
                 previous_revision=F("pk"))),
            ("study_content_card_previous_revision_id",
             lambda: self.make_card(previous_revision=replaced)),
        ):
            with self.subTest(constraint=constraint):
                with self.assertRaisesMessage(IntegrityError, constraint):
                    with transaction.atomic():
                        create()


class CardOwnershipMigrationTests(TransactionTestCase):
    """Cards and decks from before the ownership and visibility changes."""

    migrate_from = ("study_content", "0006_deck_visibility")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps

        # accounts stays fully migrated, so use the current User model.
        self.user = get_user_model().objects.create(email="author@example.com")
        old_card = old_apps.get_model("study_content", "Card").objects.create(
            author_id=self.user.pk, question="Q", answer="A", grading_type="binary",
        )
        old_deck = old_apps.get_model("study_content", "Deck").objects.create(
            owner_id=self.user.pk, name="Deck",
        )
        old_deck.cards.add(old_card)
        self.migrate_to_latest()

    def tearDown(self):
        self.migrate_to_latest()

    def migrate_to_latest(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_existing_cards_keep_their_creator_and_have_no_owner(self):
        card = Card.objects.get()
        self.assertEqual((card.created_by, card.owner, card.question), (self.user, None, "Q"))
        self.assertEqual(card.decks.get().name, "Deck")

    def test_existing_cards_are_published(self):
        self.assertEqual(Card.objects.get().visibility, "published")

    def test_existing_cards_and_decks_have_no_links(self):
        card = Card.objects.get()
        self.assertIsNone(card.parent_card)
        self.assertIsNone(card.previous_revision)
        self.assertIsNone(card.decks.get().source_deck)

    def test_existing_decks_are_authored_by_their_owner_and_have_no_owner(self):
        deck = Deck.objects.get()
        self.assertEqual((deck.author, deck.owner), (self.user, None))
