from django.contrib.auth import get_user_model
from django.test import TestCase

from .forms import CustomUserCreationForm

User = get_user_model()


class UserManagerTests(TestCase):
    def test_create_user_returns_saved_user(self):
        user = User.objects.create_user("person@example.com", "a-strong-pass-123")

        self.assertIsNotNone(user)
        self.assertIsNotNone(user.pk)
        self.assertEqual(user.email, "person@example.com")
        self.assertTrue(user.check_password("a-strong-pass-123"))

    def test_create_superuser_returns_saved_user(self):
        user = User.objects.create_superuser("admin@example.com", "a-strong-pass-123")

        self.assertIsNotNone(user)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)


class CustomUserCreationFormTests(TestCase):
    def test_save_creates_active_ai_unapproved_user(self):
        form = CustomUserCreationForm(
            data={
                "email": "new@example.com",
                "password1": "a-strong-pass-123",
                "password2": "a-strong-pass-123",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)

        user = form.save()
        user.refresh_from_db()

        self.assertTrue(user.is_active)
        self.assertEqual(user.ai_approval_status, User.AIApprovalStatus.UNAPPROVED)
