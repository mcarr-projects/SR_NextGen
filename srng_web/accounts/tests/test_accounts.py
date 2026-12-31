import re

from django.contrib.auth import aauthenticate, get_user, get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.forms import CustomUserCreationForm
from accounts.models import DUPLICATE_EMAIL_MESSAGE
from study_content.models import Deck

User = get_user_model()

PASSWORD = "a-strong-pass-123"
NEW_PASSWORD = "another-strong-pass-456"


class AccountTestCase(TestCase):
    """Request helpers shared by the page tests."""

    def sign_in(self, email, password=PASSWORD, **params):
        return self.client.post(
            reverse("login", query=params), {"username": email, "password": password},
        )

    def assert_signed_in_as(self, user):
        self.assertEqual(get_user(self.client), user)

    def assert_signed_out(self):
        self.assertFalse(get_user(self.client).is_authenticated)

    def assert_one_duplicate_email_error(self, response):
        """The page shows a single error, beside the email field."""
        context = response.context
        form = context["adminform"].form if "adminform" in context else context["form"]
        self.assertEqual(form.errors, {"email": [DUPLICATE_EMAIL_MESSAGE]})
        self.assertContains(response, DUPLICATE_EMAIL_MESSAGE, count=1)

    def assert_password(self, user, password):
        user.refresh_from_db()
        self.assertTrue(user.check_password(password))


class UserManagerTests(TestCase):
    def test_create_user_returns_saved_user(self):
        user = User.objects.create_user("person@example.com", PASSWORD)

        self.assertIsNotNone(user)
        self.assertIsNotNone(user.pk)
        user.refresh_from_db()
        self.assertEqual(user.email, "person@example.com")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)

    def test_create_superuser_returns_saved_user(self):
        user = User.objects.create_superuser("admin@example.com", PASSWORD)

        self.assertIsNotNone(user)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password(PASSWORD))

    def test_create_superuser_rejects_reduced_privileges(self):
        for flag in ("is_staff", "is_superuser"):
            with self.subTest(flag=flag):
                with self.assertRaisesMessage(ValueError, f"{flag}=True"):
                    User.objects.create_superuser(
                        "admin@example.com", PASSWORD, **{flag: False},
                    )
                self.assertFalse(User.objects.exists())

    def test_email_is_required(self):
        for email in ("", None):
            with self.subTest(email=email):
                with self.assertRaisesMessage(ValueError, "Email is required"):
                    User.objects.create_user(email, PASSWORD)
                self.assertFalse(User.objects.exists())

    def test_database_rejects_a_repeated_email(self):
        User.objects.create_user("person@example.com", PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(email="person@example.com")])
        self.assertEqual(User.objects.count(), 1)

    def test_database_rejects_the_same_email_in_different_case(self):
        User.objects.create_user("person@example.com", PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(email="PERSON@example.com")])
        self.assertEqual(User.objects.count(), 1)


class CustomUserCreationFormTests(TestCase):
    def test_save_creates_active_ai_unapproved_user(self):
        form = CustomUserCreationForm(
            data={
                "email": "new@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            }
        )

        self.assertTrue(form.is_valid(), form.errors)

        user = form.save()
        user.refresh_from_db()

        self.assertTrue(user.is_active)
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)


class SignUpTests(AccountTestCase):
    def sign_up(self, email="new@example.com", password1=PASSWORD, password2=None, **extra):
        return self.client.post(reverse("signup"), {
            "email": email,
            "password1": password1,
            "password2": password1 if password2 is None else password2,
            **extra,
        })

    def test_signed_out_home_page_links_to_the_account_pages(self):
        response = self.client.get(reverse("home"))
        for name in ("signup", "login", "password_reset"):
            with self.subTest(page=name):
                self.assertContains(response, f'href="{reverse(name)}"')

    def test_page_asks_only_for_email_and_password(self):
        response = self.client.get(reverse("signup"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["form"].fields), ["email", "password1", "password2"],
        )
        for name in ("email", "password1", "password2"):
            self.assertContains(response, f'name="{name}"')

    def test_valid_sign_up_creates_an_account_without_signing_in(self):
        response = self.sign_up()
        self.assertRedirects(response, reverse("signup_complete"))
        self.assertContains(
            self.client.get(response.url), "You can log in now. AI features require separate approval.",
        )
        user = User.objects.get()
        self.assertEqual(user.email, "new@example.com")
        self.assert_password(user, PASSWORD)
        self.assertTrue(user.is_active)
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)
        self.assert_signed_out()

    def test_posted_privileges_are_ignored(self):
        self.sign_up(
            is_staff="on", is_superuser="on",
            ai_approval_status=User.AIApprovalStatus.APPROVED,
        )
        user = User.objects.get()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)

    def test_registered_email_is_rejected(self):
        existing = User.objects.create_user("new@example.com", PASSWORD)
        for email in ("new@example.com", "NEW@example.com"):
            with self.subTest(email=email):
                self.assert_one_duplicate_email_error(self.sign_up(email, NEW_PASSWORD))
                self.assertEqual(User.objects.get(), existing)
                self.assert_password(existing, PASSWORD)

    def test_email_keeps_its_capitals_and_works_as_typed(self):
        self.sign_up("Pat.Jones@EXAMPLE.com")
        user = User.objects.get()
        self.assertEqual(user.email, "Pat.Jones@example.com")
        self.sign_in("Pat.Jones@EXAMPLE.com")
        self.assert_signed_in_as(user)

    def test_missing_or_malformed_email_is_rejected(self):
        for email, code in (("", "required"), ("not-an-email", "invalid")):
            with self.subTest(email=email):
                response = self.sign_up(email=email)
                errors = response.context["form"].errors.as_data()
                self.assertEqual([e.code for e in errors["email"]], [code])
                self.assertFalse(User.objects.exists())

    def test_unacceptable_password_is_rejected(self):
        # Each password breaks exactly one rule, so every validator is needed.
        for password1, password2, code in (
            (PASSWORD, NEW_PASSWORD, "password_mismatch"),
            ("x7#kQ2p", None, "password_too_short"),
            ("password123", None, "password_too_common"),
            ("8305716294", None, "password_entirely_numeric"),
            ("margaret.hollis@ex", None, "password_too_similar"),
        ):
            with self.subTest(code=code):
                response = self.sign_up("margaret.hollis@example.com", password1, password2)
                errors = response.context["form"].errors.as_data()
                self.assertEqual(list(errors), ["password2"])
                self.assertEqual([e.code for e in errors["password2"]], [code])
                self.assertFalse(User.objects.exists())


class SignInTests(AccountTestCase):
    def setUp(self):
        self.user = User.objects.create_user("person@example.com", PASSWORD)

    def test_email_and_password_sign_in_and_open_home(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        response = self.sign_in("person@example.com")
        self.assertRedirects(response, reverse("home"))
        self.assert_signed_in_as(self.user)
        self.assertContains(
            self.client.get(reverse("home")), "Logged in as person@example.com",
        )

    def test_email_case_does_not_matter(self):
        mixed = User.objects.create_user("Mixed.Case@example.com", PASSWORD)
        for email, user in (
            ("PERSON@EXAMPLE.COM", self.user),
            ("mixed.case@example.com", mixed),
        ):
            with self.subTest(email=email):
                self.client.logout()
                self.sign_in(email)
                self.assert_signed_in_as(user)

    async def test_async_authentication_ignores_email_case(self):
        mixed = await User.objects.acreate(email="Mixed.Case@example.com")
        mixed.set_password(PASSWORD)
        await mixed.asave()
        for email in ("Mixed.Case@example.com", "mixed.case@EXAMPLE.com"):
            with self.subTest(email=email):
                self.assertEqual(
                    await aauthenticate(username=email, password=PASSWORD), mixed,
                )

    def test_ai_approval_does_not_affect_sign_in(self):
        for status in User.AIApprovalStatus.values:
            with self.subTest(status=status):
                self.client.logout()
                User.objects.update(ai_approval_status=status)
                self.sign_in("person@example.com")
                self.assert_signed_in_as(self.user)

    def test_failed_sign_ins_look_the_same(self):
        User.objects.create_user("inactive@example.com", PASSWORD, is_active=False)
        messages = []
        for email, password in (
            ("person@example.com", NEW_PASSWORD),
            ("nobody@example.com", PASSWORD),
            ("inactive@example.com", PASSWORD),
        ):
            with self.subTest(email=email):
                response = self.sign_in(email, password)
                self.assertEqual(response.status_code, 200)
                self.assert_signed_out()
                messages.append(response.context["form"].non_field_errors())
        self.assertEqual(len(messages), 3)
        self.assertTrue(messages[0])
        self.assertEqual(messages[0], messages[1])
        self.assertEqual(messages[0], messages[2])

    def test_deactivating_a_user_ends_their_access(self):
        page = reverse("study_content:manage_decks")
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(page).status_code, 200)
        User.objects.update(is_active=False)
        self.assertRedirects(self.client.get(page), reverse("login", query={"next": page}))

    def test_return_url_is_followed_only_within_the_site(self):
        page = reverse("study_content:manage_decks")
        for target, destination in (
            (page, page),
            ("https://evil.example/", reverse("home")),
            ("//evil.example/", reverse("home")),
        ):
            with self.subTest(target=target):
                self.client.logout()
                response = self.sign_in("person@example.com", next=target)
                self.assertRedirects(response, destination)

    def test_log_out_button_signs_out_and_opens_home(self):
        # Enforcing CSRF means logout works only with the token from the page.
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        page = self.client.get(reverse("home")).content.decode()
        token = re.search(r'name="csrfmiddlewaretoken" value="(\w+)"', page).group(1)
        self.assertInHTML(
            f"""<form action="{reverse("logout")}" method="post">
                <input type="hidden" name="csrfmiddlewaretoken" value="{token}">
                <button type="submit">Log Out</button>
            </form>""",
            page,
        )
        response = self.client.post(reverse("logout"), {"csrfmiddlewaretoken": token})
        self.assertRedirects(response, reverse("home"))
        self.assert_signed_out()

    def test_opening_the_logout_url_does_not_sign_out(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assert_signed_in_as(self.user)


class PasswordTests(AccountTestCase):
    def setUp(self):
        self.user = User.objects.create_user("person@example.com", PASSWORD)
        self.other = User.objects.create_user("other@example.com", PASSWORD)

    def request_reset(self, email):
        return self.client.post(reverse("password_reset"), {"email": email})

    def open_reset_link(self):
        """Follow the emailed link as far as the new password form."""
        self.request_reset("person@example.com")
        path = re.search(r"https?://[^/]+(/\S+)", mail.outbox[-1].body).group(1)
        return path, self.client.get(path, follow=True)

    def submit_new_password(self, form_page, password):
        return self.client.post(
            form_page.request["PATH_INFO"],
            {"new_password1": password, "new_password2": password},
        )

    def test_reset_emails_only_the_account_holder(self):
        self.assertEqual(self.client.get(reverse("password_reset")).status_code, 200)
        response = self.request_reset("person@example.com")
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual([m.recipients() for m in mail.outbox], [["person@example.com"]])
        self.assert_password(self.user, PASSWORD)

    def test_reset_ignores_email_case(self):
        User.objects.create_user("Mixed.Case@example.com", PASSWORD)
        for email, stored in (
            ("PERSON@example.com", "person@example.com"),
            ("mixed.case@example.com", "Mixed.Case@example.com"),
        ):
            with self.subTest(email=email):
                mail.outbox.clear()
                self.request_reset(email)
                self.assertEqual([m.recipients() for m in mail.outbox], [[stored]])

    @override_settings(ALLOWED_HOSTS=["srng.example"])
    def test_reset_link_uses_the_requested_domain_and_protocol(self):
        for secure, prefix in (
            (True, "https://srng.example/accounts/reset/"),
            (False, "http://srng.example/accounts/reset/"),
        ):
            with self.subTest(secure=secure):
                mail.outbox.clear()
                self.client.post(
                    reverse("password_reset"), {"email": "person@example.com"},
                    secure=secure, headers={"host": "srng.example"},
                )
                links = re.findall(r"https?://\S+", mail.outbox[0].body)
                self.assertEqual(len(links), 1)
                self.assertTrue(links[0].startswith(prefix), links[0])

    def test_reset_does_not_reveal_unknown_or_inactive_accounts(self):
        User.objects.create_user("inactive@example.com", PASSWORD, is_active=False)
        for email in ("nobody@example.com", "inactive@example.com"):
            with self.subTest(email=email):
                response = self.request_reset(email)
                self.assertRedirects(response, reverse("password_reset_done"))
                self.assertEqual(mail.outbox, [])

    def test_reset_link_replaces_the_password_once(self):
        path, form_page = self.open_reset_link()
        self.assertTrue(form_page.context["validlink"])
        response = self.submit_new_password(form_page, NEW_PASSWORD)
        self.assertRedirects(response, reverse("password_reset_complete"))
        self.assert_password(self.user, NEW_PASSWORD)
        self.assert_password(self.other, PASSWORD)

        self.assertFalse(self.client.get(path, follow=True).context["validlink"])

    def test_reset_rejects_a_weak_password(self):
        _, form_page = self.open_reset_link()
        response = self.submit_new_password(form_page, "password123")
        self.assertTrue(response.context["form"].has_error(
            "new_password2", "password_too_common",
        ))
        self.assert_password(self.user, PASSWORD)

    def change_password(self, old_password):
        return self.client.post(reverse("password_change"), {
            "old_password": old_password,
            "new_password1": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        })

    def test_signed_out_visitor_cannot_change_a_password(self):
        page = reverse("password_change")
        login = reverse("login", query={"next": page})
        self.assertRedirects(self.client.get(page), login)
        self.assertRedirects(self.change_password(PASSWORD), login)
        self.assert_password(self.user, PASSWORD)

    def test_password_change_requires_the_current_password(self):
        self.client.force_login(self.user)
        response = self.change_password("wrong-pass-789")
        self.assertTrue(response.context["form"].has_error("old_password"))
        self.assert_password(self.user, PASSWORD)

        response = self.change_password(PASSWORD)
        self.assertRedirects(response, reverse("password_change_done"))
        self.assert_password(self.user, NEW_PASSWORD)
        self.assert_password(self.other, PASSWORD)
        self.assert_signed_in_as(self.user)


class UserAdminTests(AccountTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.com", PASSWORD)
        self.user = User.objects.create_user("person@example.com", PASSWORD)
        self.changelist = reverse("admin:accounts_user_changelist")
        self.add_url = reverse("admin:accounts_user_add")
        self.change_url = reverse("admin:accounts_user_change", args=[self.user.pk])
        self.delete_url = reverse("admin:accounts_user_delete", args=[self.user.pk])
        self.password_url = reverse(
            "admin:auth_user_password_change", args=[self.user.pk],
        )
        self.client.force_login(self.admin)

    def add_user(self, email="new@example.com", **extra):
        return self.client.post(self.add_url, {
            "email": email, "password1": PASSWORD, "password2": PASSWORD,
            "ai_approval_status": User.AIApprovalStatus.APPROVED,
            "is_active": "on", **extra,
        })

    def change_user(self, **changes):
        """Submit the change form as displayed, apart from `changes`."""
        form = self.client.get(self.change_url).context["adminform"].form
        data = {
            "email": form["email"].value(),
            "first_name": form["first_name"].value(),
            "last_name": form["last_name"].value(),
            "ai_approval_status": form["ai_approval_status"].value(),
            "date_joined_0": self.user.date_joined.strftime("%Y-%m-%d"),
            "date_joined_1": self.user.date_joined.strftime("%H:%M:%S"),
            **{
                flag: "on" for flag in ("is_active", "is_staff", "is_superuser")
                if form[flag].value()
            },
            **changes,
        }
        return self.client.post(
            self.change_url, {k: v for k, v in data.items() if v is not None},
        )

    def users_without_dates(self):
        return list(User.objects.order_by("pk").values(
            "pk", "email", "password", "first_name", "last_name", "is_active",
            "is_staff", "is_superuser", "ai_approval_status",
        ))

    def assert_user_admin_is_refused(self, assert_refused):
        before = self.users_without_dates()
        for name, request in (
            ("list", lambda: self.client.get(self.changelist)),
            ("open", lambda: self.client.get(self.change_url)),
            ("add", self.add_user),
            ("change", lambda: self.client.post(self.change_url, {
                "email": "taken-over@example.com", "ai_approval_status": "approved",
                "is_active": "on", "is_superuser": "on",
                "date_joined_0": "2026-01-01", "date_joined_1": "00:00:00",
            })),
            ("password", lambda: self.client.post(self.password_url, {
                "password1": NEW_PASSWORD, "password2": NEW_PASSWORD,
            })),
            ("delete", lambda: self.client.post(self.delete_url, {"post": "yes"})),
        ):
            with self.subTest(request=name):
                assert_refused(request())
                self.assertEqual(self.users_without_dates(), before)

    def test_non_staff_and_signed_out_users_are_sent_to_the_admin_login(self):
        def assert_refused(response):
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.url.startswith(reverse("admin:login")))

        for user in (self.user, None):
            with self.subTest(user=user):
                self.client.logout()
                if user:
                    self.client.force_login(user)
                self.assert_user_admin_is_refused(assert_refused)

    def test_staff_without_user_permissions_are_refused(self):
        staff = User.objects.create_user("staff@example.com", PASSWORD, is_staff=True)
        self.client.force_login(staff)
        self.assert_user_admin_is_refused(
            lambda response: self.assertEqual(response.status_code, 403),
        )

    def test_staff_with_only_view_permission_cannot_change_users(self):
        staff = User.objects.create_user("staff@example.com", PASSWORD, is_staff=True)
        staff.user_permissions.add(Permission.objects.get(
            codename="view_user", content_type__app_label="accounts",
        ))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.change_url).status_code, 200)
        response = self.client.post(self.change_url, {"ai_approval_status": "approved"})
        self.assertEqual(response.status_code, 403)
        self.user.refresh_from_db()
        self.assertEqual(self.user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)

    def test_list_is_sorted_searched_and_filtered(self):
        approved = User.objects.create_user(
            "bea@example.com", PASSWORD, ai_approval_status="approved",
        )
        self.assertContains(
            self.client.get(self.changelist), "?ai_approval_status__exact=approved",
        )
        for query, expected in (
            ({}, [self.admin, approved, self.user]),
            ({"q": "person"}, [self.user]),
            ({"ai_approval_status__exact": "approved"}, [approved]),
        ):
            with self.subTest(query=query):
                response = self.client.get(self.changelist, query)
                self.assertEqual(list(response.context["cl"].queryset), expected)

    def test_admin_can_add_a_user_who_can_sign_in(self):
        self.assertEqual(self.client.get(self.add_url).status_code, 200)
        response = self.add_user()
        user = User.objects.get(email="new@example.com")
        self.assertRedirects(
            response, reverse("admin:accounts_user_change", args=[user.pk]),
        )
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.APPROVED)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.client.logout()
        self.sign_in("new@example.com")
        self.assert_signed_in_as(user)

    def test_registered_email_is_reported_when_adding_or_changing(self):
        before = self.users_without_dates()
        for name, submit, email in (
            ("add", self.add_user, "person@example.com"),
            ("add", self.add_user, "PERSON@example.com"),
            ("change", self.change_user, "admin@example.com"),
            ("change", self.change_user, "ADMIN@example.com"),
        ):
            with self.subTest(form=name, email=email):
                self.assert_one_duplicate_email_error(submit(email=email))
                self.assertEqual(self.users_without_dates(), before)

    def test_admin_can_change_the_case_of_an_email(self):
        response = self.change_user(email="Person@example.com")
        self.assertRedirects(response, self.changelist)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "Person@example.com")

    def test_admin_can_set_each_ai_approval_status(self):
        # None of these are defaults, so resetting any of them would be noticed.
        User.objects.filter(pk=self.user.pk).update(
            first_name="Pat", last_name="Jones",
            is_active=False, is_staff=True, is_superuser=True,
        )
        # Ends on the default so that every submission changes the stored value.
        for status in ("pending", "approved", "rejected", "unapproved"):
            with self.subTest(status=status):
                expected = self.users_without_dates()
                expected[1]["ai_approval_status"] = status
                response = self.change_user(ai_approval_status=status)
                self.assertRedirects(response, self.changelist)
                self.assertEqual(self.users_without_dates(), expected)

    def test_unknown_ai_approval_status_is_rejected(self):
        response = self.change_user(ai_approval_status="maybe")
        self.assertTrue(response.context["adminform"].form.has_error(
            "ai_approval_status", "invalid_choice",
        ))
        self.user.refresh_from_db()
        self.assertEqual(self.user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)

    def test_admin_can_deactivate_a_user(self):
        response = self.change_user(is_active=None)
        self.assertRedirects(response, self.changelist)
        self.assert_password(self.user, PASSWORD)
        self.assertFalse(self.user.is_active)
        self.client.logout()
        self.sign_in("person@example.com")
        self.assert_signed_out()

    def test_change_form_cannot_overwrite_the_password(self):
        response = self.change_user(password="posted-text", first_name="Pat")
        self.assertRedirects(response, self.changelist)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Pat")
        self.assert_password(self.user, PASSWORD)

    def test_admin_can_set_a_users_password(self):
        response = self.client.post(self.password_url, {
            "password1": NEW_PASSWORD, "password2": NEW_PASSWORD,
        })
        self.assertRedirects(response, self.change_url)
        self.assert_password(self.user, NEW_PASSWORD)
        self.assert_password(self.admin, PASSWORD)

    def test_admin_can_delete_a_user_who_owns_nothing(self):
        response = self.client.post(self.delete_url, {"post": "yes"})
        self.assertRedirects(response, self.changelist)
        self.assertEqual(User.objects.get(), self.admin)

    def test_admin_cannot_delete_a_deck_owner(self):
        deck = Deck.objects.create(
            author=self.user, owner=self.user, name="Shared deck", visibility="private",
        )
        unrelated = User.objects.create_user("unrelated@example.com", PASSWORD)
        for name, url, data in (
            ("single", self.delete_url, {"post": "yes"}),
            ("bulk", self.changelist, {
                "action": "delete_selected", "post": "yes",
                "_selected_action": [self.user.pk, unrelated.pk],
            }),
        ):
            with self.subTest(delete=name):
                response = self.client.post(url, data)
                self.assertContains(response, "Shared deck")
                self.assertEqual(User.objects.count(), 3)
                self.assertEqual(Deck.objects.get(), deck)
