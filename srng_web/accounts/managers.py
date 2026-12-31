from django.contrib.auth.base_user import BaseUserManager
from django.db.models import CharField, Value
from django.db.models.functions import Lower


class UserManager(BaseUserManager):
    def matching(self, email):
        """Users with this email, ignoring case.

        It uses the same expression as the unique constraint on User, so it
        can never match two users.
        """
        return self.alias(email_lower=Lower("email")).filter(
            email_lower=Lower(Value(email, output_field=CharField()))
        )

    # Django calls these to authenticate. The async version does not use the
    # sync one, so both need overriding.
    def get_by_natural_key(self, email):
        return self.matching(email).get()

    async def aget_by_natural_key(self, email):
        return await self.matching(email).aget()

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")

        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")

        return self.create_user(email, password, **extra_fields)
