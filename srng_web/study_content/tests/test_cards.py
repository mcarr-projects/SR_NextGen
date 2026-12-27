from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from study_content.models import Card, Tag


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
