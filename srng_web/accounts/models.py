from django.db import models
from django.contrib.auth.models import AbstractUser
from .managers import UserManager


class User(AbstractUser):
    class AIApprovalStatus(models.TextChoices):
        UNAPPROVED = "unapproved", "Unapproved"
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    username = None
    email = models.EmailField(unique=True)

    ai_approval_status = models.CharField(
        max_length=10,
        choices=AIApprovalStatus.choices,
        default=AIApprovalStatus.UNAPPROVED,
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()
