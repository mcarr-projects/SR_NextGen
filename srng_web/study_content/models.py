from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.conf import settings


def normalize_tag_name(name):
    """Collapse whitespace and capitalize the first letter of each word.

    Only the first letter changes, so acronyms and mixed case survive:
    "machine  learning" -> "Machine Learning", "SQL" -> "SQL", "iOS" -> "IOS".
    """
    return " ".join(word[:1].upper() + word[1:] for word in name.split())


class TagManager(models.Manager):
    def get_or_create_normalized(self, name):
        """Return the tag matching ``name`` regardless of case, creating it if needed."""
        name = normalize_tag_name(name)
        tag = self.filter(name__iexact=name).first()
        if tag is not None:
            return tag, False
        return self.create(name=name), True


class Tag(models.Model):
    name = models.CharField(max_length=100, unique=True)

    objects = TagManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="study_content_tag_name_case_insensitive_unique",
                violation_error_message="A tag with this name already exists.",
            ),
        ]

    def save(self, *args, **kwargs):
        self.name = normalize_tag_name(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class Card(models.Model):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='authored_cards',
    )
    class Length(models.TextChoices):
        SHORT = "short", "Short"
        MEDIUM = "medium", "Medium"
        LONG = "long", "Long"

    class GradingType(models.TextChoices):
        BINARY = "binary", "Correct / Incorrect"
        SCALED = "scaled", "Scaled"

    question = models.TextField()
    answer = models.TextField()
    length = models.CharField(
        max_length=6,
        choices=Length,
        default=Length.SHORT,
    )
    grading_type = models.CharField(
        max_length=6,
        choices=GradingType,
    )
    grading_criteria = models.TextField(blank=True)
    llm_grading_info = models.TextField(blank=True)
    is_deprecated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    tags = models.ManyToManyField(
        Tag,
        related_name='cards',
        blank=True,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    length__in=["short", "medium", "long"]
                ),
                name="study_content_card_valid_length",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    grading_type__in=["binary", "scaled"]
                ),
                name="study_content_card_valid_grading_type",
            ),
        ]

    def clean(self):
        super().clean()

        for field_name in (
            "question",
            "answer",
            "grading_criteria",
            "llm_grading_info",
        ):
            value = getattr(self, field_name)

            if isinstance(value, str):
                setattr(self, field_name, value.strip())

        errors = {}

        if not self.question:
            errors["question"] = "Question cannot be empty."

        if not self.answer:
            errors["answer"] = "Answer cannot be empty."

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.question

