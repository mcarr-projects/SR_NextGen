from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.contrib.auth.models import AbstractUser
from .managers import UserManager

DUPLICATE_EMAIL_MESSAGE = "User with this Email already exists."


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

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_user_email_case_insensitive_unique",
                violation_error_message=DUPLICATE_EMAIL_MESSAGE,
            ),
        ]

    def validate_constraints(self, exclude=None):
        """Report a duplicate email on the email field.

        Django reports expression constraints at the top of the form. Naming
        the field puts the error beside it, and stops the unique=True check
        from adding a second copy when the emails are identical.
        """
        try:
            super().validate_constraints(exclude=exclude)
        except ValidationError as error:
            errors = error.error_dict
            for e in errors.pop(NON_FIELD_ERRORS, []):
                is_email = e.message == DUPLICATE_EMAIL_MESSAGE
                errors.setdefault("email" if is_email else NON_FIELD_ERRORS, []).append(e)
            raise
