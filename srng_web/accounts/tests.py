from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .forms import CustomUserCreationForm

User = get_user_model()


class UserManagerTests(TestCase):
    def test_create_user_returns_saved_user(self):
        user = User.objects.create_user('person@example.com', 'a-strong-pass-123')

        self.assertIsNotNone(user)
        self.assertIsNotNone(user.pk)
        self.assertEqual(user.email, 'person@example.com')
        self.assertTrue(user.check_password('a-strong-pass-123'))

    def test_create_superuser_returns_saved_user(self):
        user = User.objects.create_superuser('admin@example.com', 'a-strong-pass-123')

        self.assertIsNotNone(user)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)


class CustomUserCreationFormTests(TestCase):
    def test_save_creates_inactive_pending_user(self):
        form = CustomUserCreationForm(data={
            'email': 'new@example.com',
            'password1': 'a-strong-pass-123',
            'password2': 'a-strong-pass-123',
        })
        self.assertTrue(form.is_valid(), form.errors)

        user = form.save()
        user.refresh_from_db()

        self.assertFalse(user.is_active)
        self.assertEqual(user.approval_status, User.ApprovalStatus.PENDING)


class ApprovalTests(TestCase):
    password = 'a-strong-pass-123'

    def setUp(self):
        self.admin = User.objects.create_superuser('admin@example.com', self.password)
        self.pending = User.objects.create_user(
            'pending@example.com', self.password, is_active=False,
        )

    def can_log_in(self, user):
        return self.client.login(email=user.email, password=self.password)

    def run_action(self, action, *users):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('admin:accounts_user_changelist'), {
            'action': action,
            '_selected_action': [u.pk for u in users],
        })
        self.client.logout()
        return response

    def test_pending_user_cannot_log_in(self):
        self.assertFalse(self.can_log_in(self.pending))

    def test_approve_and_reject_methods(self):
        self.pending.approve()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.APPROVED)
        self.assertTrue(self.pending.is_active)

        self.pending.reject()
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.REJECTED)
        self.assertFalse(self.pending.is_active)

    def test_approve_action_lets_user_log_in(self):
        self.run_action('approve_users', self.pending)
        self.assertTrue(self.can_log_in(self.pending))

    def test_reject_action_blocks_previously_approved_user(self):
        self.pending.approve()
        self.run_action('reject_users', self.pending)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.approval_status, User.ApprovalStatus.REJECTED)
        self.assertFalse(self.can_log_in(self.pending))

    def test_actions_skip_superusers(self):
        self.run_action('reject_users', self.admin)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.approval_status, User.ApprovalStatus.APPROVED)

    def test_editing_status_in_admin_syncs_is_active(self):
        self.client.force_login(self.admin)
        url = reverse('admin:accounts_user_change', args=[self.pending.pk])
        response = self.client.post(url, {
            'email': self.pending.email,
            'first_name': '',
            'last_name': '',
            'approval_status': 'approved',
            'date_joined_0': '2026-01-01',
            'date_joined_1': '00:00:00',
        })
        self.assertEqual(response.status_code, 302)
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.is_active)

    def test_editing_other_fields_leaves_is_active_alone(self):
        self.client.force_login(self.admin)
        url = reverse('admin:accounts_user_change', args=[self.admin.pk])
        response = self.client.post(url, {
            'email': self.admin.email,
            'first_name': 'Ada',
            'last_name': '',
            'approval_status': 'approved',
            'is_active': 'on',
            'is_staff': 'on',
            'is_superuser': 'on',
            'date_joined_0': '2026-01-01',
            'date_joined_1': '00:00:00',
        })
        self.assertEqual(response.status_code, 302)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
