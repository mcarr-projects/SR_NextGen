from django.db import models
from django.contrib.auth.models import AbstractUser
from .managers import UserManager
# Create your models here.

class User(AbstractUser):
    class ApprovalStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    username = None
    email = models.EmailField(unique=True)

    approval_status = models.CharField(
        max_length=10,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []
    objects = UserManager()

    def approve(self):
        self.approval_status = self.ApprovalStatus.APPROVED
        self.is_active = True
        self.save(update_fields=['approval_status', 'is_active'])

    def reject(self):
        self.approval_status = self.ApprovalStatus.REJECTED
        self.is_active = False
        self.save(update_fields=['approval_status', 'is_active'])

    def sync_active_with_approval(self):
        """Make is_active match approval_status (only approved users can log in)."""
        self.is_active = self.approval_status == self.ApprovalStatus.APPROVED
