from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from study_content.models import Card, Deck, Tag


class CardCreationTests(TestCase):
    def setUp(self):
        self.author = get_user_model().objects.create(email="author@example.com")
        self.client.force_login(self.author)
        self.url = reverse("study_content:add_card")
        self.data = {
            "question": "What is the capital of Japan?",
            "answer": "Tokyo",
            "length": "short",
            "grading_type": "binary",
        }

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        login_url = f"{reverse('login')}?next={self.url}"
        self.assertRedirects(self.client.get(self.url), login_url)
        self.assertRedirects(self.client.post(self.url, self.data), login_url)
        self.assertFalse(Card.objects.exists())

    def test_signed_in_user_can_save_a_card(self):
        response = self.client.post(self.url, self.data, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, "Card Created")
        card = Card.objects.get()
        self.assertEqual(card.author, self.author)
        self.assertEqual(card.question, "What is the capital of Japan?")
        self.assertEqual(card.answer, "Tokyo")
        self.assertFalse(card.is_deprecated)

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
        for field, value in (
            ("question", ""), ("question", " \n "),
            ("answer", ""), ("answer", " \n "),
            ("length", ""), ("length", "huge"),
            ("grading_type", ""), ("grading_type", "vibes"),
        ):
            with self.subTest(field=field, value=value):
                response = self.client.post(self.url, {**self.data, field: value})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["form"].errors), [field])
                self.assertFalse(Card.objects.exists())

    def test_rejected_card_keeps_what_was_typed(self):
        response = self.client.post(self.url, {**self.data, "answer": ""})
        self.assertContains(response, "What is the capital of Japan?")

    def test_author_and_deprecation_cannot_be_set_by_the_request(self):
        other = get_user_model().objects.create(email="other@example.com")
        self.client.post(
            self.url, {**self.data, "author": other.pk, "is_deprecated": "on"},
        )
        card = Card.objects.get()
        self.assertEqual(card.author, self.author)
        self.assertFalse(card.is_deprecated)


class CardBrowserTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.author = User.objects.create(email="author@example.com")
        self.other = User.objects.create(email="other@example.com")
        self.staff = User.objects.create(email="staff@example.com", is_staff=True)
        self.first = self.make_card("First question")
        self.second = self.make_card("Second question", author=self.other)
        self.url = reverse("study_content:card_browse")
        self.client.force_login(self.author)

    def make_card(self, question, **kwargs):
        return Card.objects.create(**{
            "author": self.author, "question": question, "answer": "A",
            "grading_type": "binary", **kwargs,
        })

    def browse(self, *tags):
        return self.client.get(self.url, {"tag": tags})

    def test_anonymous_visitor_is_redirected_to_login(self):
        self.client.logout()
        self.assertRedirects(
            self.client.get(self.url), f"{reverse('login')}?next={self.url}",
        )

    def test_navigation_links_to_card_pages(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, self.url)
        self.assertContains(response, reverse("study_content:add_card"))

    def test_everyone_sees_every_authors_cards_oldest_first(self):
        for user in (self.staff, self.author, self.other):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertEqual(
                    list(self.browse().context["cards"]), [self.first, self.second],
                )

    def test_author_emails_are_not_shown(self):
        for user in (self.staff, self.author, self.other):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                response = self.browse()
                self.assertContains(response, "First question")
                self.assertNotContains(response, self.author.email)
                self.assertNotContains(response, self.other.email)

    def test_card_details_are_shown(self):
        card = self.make_card(
            "Detailed question", answer="Detailed answer", length="medium",
            grading_type="scaled", grading_criteria="Detailed criteria",
            llm_grading_info="Detailed info",
        )
        card.tags.add(Tag.objects.create(name="History"))
        response = self.browse("History")
        for text in (
            "Detailed question", "Detailed answer", "Medium", "Scaled",
            "Detailed criteria", "Detailed info", f"ID: {card.pk}",
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_selected_tags_must_all_match(self):
        history, japan = (Tag.objects.create(name=n) for n in ("History", "Japan"))
        self.first.tags.add(history, japan)
        self.second.tags.add(history)
        self.assertEqual(
            list(self.browse("History").context["cards"]), [self.first, self.second],
        )
        self.assertEqual(
            list(self.browse("History", "Japan").context["cards"]), [self.first],
        )

    def test_unknown_tag_matches_no_cards(self):
        response = self.browse("Nonexistent")
        self.assertEqual(list(response.context["cards"]), [])
        self.assertContains(response, "No matching cards.")

    def test_tag_choices_are_sorted_by_name(self):
        for name in ("Japan", "Art", "History"):
            Tag.objects.create(name=name)
        self.assertEqual(
            [tag.name for tag in self.browse().context["tags"]],
            ["Art", "History", "Japan"],
        )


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

    def test_deprecating_again_changes_nothing(self):
        self.client.post(self.url)
        self.card.refresh_from_db()
        updated_at = self.card.updated_at
        response = self.client.get(self.url)
        self.assertContains(response, "This card is already deprecated.")
        self.assertNotContains(response, "<form")
        self.assertRedirects(self.client.post(self.url), self.browse_url)
        self.assert_deprecated(True)
        self.assertEqual(self.card.updated_at, updated_at)

    def test_staff_can_deprecate_another_users_card(self):
        staff = get_user_model().objects.create(email="staff@example.com", is_staff=True)
        self.client.force_login(staff)
        self.assertContains(self.client.get(self.browse_url), self.url)
        self.assertContains(self.client.get(self.url), "Old question")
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

        self.client.post(url, {**self.data, "tags": [tag.pk]})
        card.refresh_from_db()
        self.assertFalse(card.is_deprecated)

    def test_new_card_can_still_be_added(self):
        response = self.client.post(reverse("admin:study_content_card_add"), self.data)
        self.assertRedirects(response, reverse("admin:study_content_card_changelist"))
        card = Card.objects.get()
        self.assertEqual(
            (card.question, card.answer, card.grading_criteria),
            ("New question", "New answer", "New criteria"),
        )

    def test_cards_can_be_deleted_keeping_their_decks_and_tags(self):
        delete_selected = {"action": "delete_selected", "post": "yes"}
        for name in ("single", "bulk"):
            with self.subTest(name=name):
                card = Card.objects.create(
                    author=self.admin, question="Q", answer="A", grading_type="binary",
                )
                deck = Deck.objects.create(owner=self.admin, name=name)
                deck.cards.add(card)
                tag = Tag.objects.create(name=name)
                card.tags.add(tag)
                changelist = reverse("admin:study_content_card_changelist")
                if name == "single":
                    url = reverse("admin:study_content_card_delete", args=[card.pk])
                    response = self.client.post(url, {"post": "yes"})
                else:
                    response = self.client.post(
                        changelist, {**delete_selected, "_selected_action": [card.pk]},
                    )
                self.assertRedirects(response, changelist)
                self.assertFalse(Card.objects.exists())
                self.assertTrue(Deck.objects.filter(pk=deck.pk).exists())
                self.assertFalse(deck.cards.exists())
                self.assertTrue(Tag.objects.filter(pk=tag.pk).exists())

    def test_deleting_a_card_requires_admin_permission(self):
        card = Card.objects.create(
            author=self.admin, question="Q", answer="A", grading_type="binary",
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
        self.author = get_user_model().objects.create(email="author@example.com")
        self.tag = Tag.objects.create(name="History")
        self.card = self.make_card()
        self.card.tags.add(self.tag)

    def make_card(self, **kwargs):
        return Card.objects.create(**{
            "author": self.author, "question": "Q", "answer": "A",
            "grading_type": "binary", **kwargs,
        })

    def test_deprecation_keeps_tags(self):
        self.client.force_login(self.author)
        self.client.post(reverse("study_content:deprecate_card", args=[self.card.pk]))
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_deprecated)
        self.assertEqual(list(self.card.tags.all()), [self.tag])

    def test_card_author_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.author.delete()
        self.assertTrue(Card.objects.filter(pk=self.card.pk).exists())

    def test_deleting_a_tag_keeps_its_cards(self):
        self.tag.delete()
        self.assertEqual(Card.objects.get(), self.card)
        self.assertFalse(self.card.tags.exists())

    def test_database_rejects_invalid_rows(self):
        CardTag = Card.tags.through
        for constraint, create in (
            ("study_content_card_valid_length",
             lambda: self.make_card(length="huge")),
            ("study_content_card_valid_grading_type",
             lambda: self.make_card(grading_type="vibes")),
            ("study_content_card_tags_card_id_tag_id",
             lambda: CardTag.objects.create(card=self.card, tag=self.tag)),
        ):
            with self.subTest(constraint=constraint):
                with self.assertRaisesMessage(IntegrityError, constraint):
                    with transaction.atomic():
                        create()
