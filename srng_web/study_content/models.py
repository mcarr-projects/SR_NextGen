from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Value
from django.db.models.functions import Lower
from django.conf import settings


def normalize_tag_name(name):
    """Collapse whitespace and capitalize the first letter of each word.

    Only the first letter changes, so acronyms and mixed case survive:
    "machine  learning" -> "Machine Learning", "SQL" -> "SQL", "iOS" -> "IOS".
    """
    return " ".join(word[:1].upper() + word[1:] for word in name.split())


class TagQuerySet(models.QuerySet):
    def matching(self, name):
        """Tags equal to ``name`` under the database's LOWER().

        This is the single definition of "the same tag". It is the same
        expression as the unique constraint on Tag, so lookups, form
        de-duplication, the merge migration and the database always agree,
        including for non-ASCII text where Python's lower()/casefold() and
        the database's collation can differ.
        """
        return self.alias(name_lower=Lower("name")).filter(
            name_lower=Lower(Value(name, output_field=models.CharField()))
        )

    def used_on(self, cards):
        """Tags on at least one of ``cards``.

        Pass only cards the user can see, because a tag's name could reveal
        something about another user's private cards.
        """
        return self.filter(cards__in=cards).distinct()


class TagManager(models.Manager.from_queryset(TagQuerySet)):
    def get_or_create_normalized(self, name):
        """Return the tag matching ``name``, creating it if needed.

        Safe when two requests create the same new tag at once: the loser of
        the race hits the unique constraint, rolls back to a savepoint and
        returns the winner's tag instead of raising.
        """
        name = normalize_tag_name(name)
        tag = self.matching(name).first()
        if tag is not None:
            return tag, False
        try:
            with transaction.atomic(using=self.db):
                return self.create(name=name), True
        except IntegrityError:
            tag = self.matching(name).first()
            if tag is None:
                raise
            return tag, False


class Tag(models.Model):
    """A global tag.

    Normalization (normalize_tag_name) runs in clean() and save(), so it is
    enforced by the application, not the database: bulk_create() and
    QuerySet.update() bypass it. Case-insensitive uniqueness is enforced by
    the database for every write path.
    """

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

    def clean(self):
        # Runs before ModelForm uniqueness and constraint validation, so a
        # form sees the normalized name and reports a clash as a form error
        # rather than an IntegrityError on save.
        super().clean()
        self.name = normalize_tag_name(self.name)

    def save(self, *args, **kwargs):
        self.name = normalize_tag_name(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class CardQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Published cards plus the user's own.

        Staff have no access to other users' private cards here. They use the
        admin for that. A deprecated published card is withdrawn, so only staff
        still see it.
        """
        published = models.Q(visibility=Card.Visibility.PUBLISHED)
        if not user.is_staff:
            published &= models.Q(is_deprecated=False)
        return self.filter(published | models.Q(owner=user))


class FixedFieldsModel(models.Model):
    """Refuses to save changes to FIXED_FIELDS after creation.

    The admin names a field in ``allow_changes_to`` to correct it on purpose.
    QuerySet.update() and bulk_update() skip this check.
    """

    FIXED_FIELDS = ()

    class Meta:
        abstract = True

    def save(self, *args, allow_changes_to=(), **kwargs):
        if not self._state.adding:
            saved = type(self).objects.filter(pk=self.pk).values(
                *self.FIXED_FIELDS,
            ).first()
            for name, value in (saved or {}).items():
                if name not in allow_changes_to and getattr(self, name) != value:
                    raise ValueError(
                        f"A {self._meta.verbose_name}'s {name} cannot change "
                        "after creation."
                    )
        super().save(*args, **kwargs)


class Card(FixedFieldsModel):
    # Who created this record, including each later copy or revision.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_cards',
    )
    # Anyone else who contributed to the card as published. Private edits
    # don't add anyone.
    co_authors = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through='CardCoAuthor',
        related_name='co_authored_cards',
        blank=True,
    )
    # Whose private card this is. A published card has no owner.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='cards',
        null=True,
        blank=True,
    )

    class Visibility(models.TextChoices):
        PUBLISHED = 'published', 'Published'
        PRIVATE = 'private', 'Private'

    class Length(models.TextChoices):
        SHORT = "short", "Short"
        MEDIUM = "medium", "Medium"
        LONG = "long", "Long"

    class GradingType(models.TextChoices):
        BINARY = "binary", "Correct / Incorrect"
        SCALED = "scaled", "Scaled"

    # Private cards are hidden from everyone but their owner, outside the admin.
    # Set at creation. A card moves between the two only by being copied.
    visibility = models.CharField(
        max_length=9,
        choices=Visibility,
        default=Visibility.PRIVATE,
    )
    # The published card this private card was imported from.
    parent_card = models.ForeignKey(
        'self',
        on_delete=models.PROTECT,
        related_name='private_copies',
        null=True,
        blank=True,
        editable=False,
    )
    # The card this one replaced. One-to-one, so a card has at most one
    # replacement and its history is a single line. PROTECT means that
    # history can only be deleted from its newest card backwards.
    previous_revision = models.OneToOneField(
        'self',
        on_delete=models.PROTECT,
        related_name='next_revision',
        null=True,
        blank=True,
        editable=False,
    )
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

    objects = CardQuerySet.as_manager()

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
            models.CheckConstraint(
                condition=models.Q(visibility__in=['published', 'private']),
                name='study_content_card_valid_visibility',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(visibility='published', owner__isnull=True)
                    | models.Q(visibility='private', owner__isnull=False)
                ),
                name='study_content_card_only_private_has_owner',
                violation_error_message=(
                    'A private card needs an owner. A published card cannot have one.'
                ),
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(visibility='private')
                    | models.Q(parent_card__isnull=True)
                ),
                name='study_content_card_published_has_no_parent',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(previous_revision__isnull=True)
                    | ~models.Q(previous_revision=models.F('id'))
                ),
                name='study_content_card_not_own_revision',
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

    def can_be_managed_by(self, user):
        """Staff manage published cards. Owners manage their private ones."""
        if self.visibility == self.Visibility.PUBLISHED:
            return user.is_staff
        return self.owner_id == user.pk

    # Who created a card, whether it is published, where it came from and what it
    # replaced never change.
    FIXED_FIELDS = (
        'created_by_id', 'visibility', 'parent_card_id', 'previous_revision_id',
    )

    def __str__(self):
        return self.question


class CardCoAuthor(models.Model):
    """Credit for someone besides the author who contributed to a published card.

    An explicit model so that deleting a user can't silently remove the credit.
    """

    card = models.ForeignKey(Card, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['card', 'user'],
                name='study_content_cardcoauthor_unique',
            ),
        ]

    def __str__(self):
        return f'{self.card}: {self.user}'


class DeckQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Published decks plus the user's own.

        As with cards, staff reach other users' private decks only in the admin.
        """
        return self.filter(
            models.Q(visibility=Deck.Visibility.PUBLISHED) | models.Q(owner=user)
        )


class Deck(FixedFieldsModel):
    """A named collection of cards, either published or private to its owner."""

    # Changing the visibility or owner would leave cards in the deck that it
    # can't hold.
    FIXED_FIELDS = ('author_id', 'visibility', 'owner_id')

    class Visibility(models.TextChoices):
        PUBLISHED = 'published', 'Published'
        PRIVATE = 'private', 'Private'

    # Who made the deck. Set at creation. Only the admin can correct it.
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='authored_decks',
    )
    # Whose private deck this is. A published deck has no owner.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='decks',
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    visibility = models.CharField(
        max_length=9,
        choices=Visibility,
        default=Visibility.PRIVATE,
    )
    # The published deck this private deck was imported from.
    source_deck = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='imported_decks',
        null=True,
        blank=True,
        editable=False,
    )
    cards = models.ManyToManyField(
        Card,
        through='DeckCard',
        related_name='decks',
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = DeckQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(visibility__in=['published', 'private']),
                name='study_content_deck_valid_visibility',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(visibility='published', owner__isnull=True)
                    | models.Q(visibility='private', owner__isnull=False)
                ),
                name='study_content_deck_only_private_has_owner',
                violation_error_message=(
                    'A private deck needs an owner. A published deck cannot have one.'
                ),
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(visibility='private')
                    | models.Q(source_deck__isnull=True)
                ),
                name='study_content_deck_published_has_no_source',
            ),
            models.UniqueConstraint(
                'owner',
                Lower('name'),
                name='study_content_deck_owner_name_unique',
                violation_error_message='This user already has a deck with this name.',
            ),
            # The constraint above ignores decks without an owner.
            models.UniqueConstraint(
                Lower('name'),
                condition=models.Q(visibility='published'),
                name='study_content_deck_published_name_unique',
                violation_error_message=(
                    'A published deck with this name already exists.'
                ),
            ),
        ]

    def can_be_edited_by(self, user):
        """Staff edit published decks. Owners edit their private ones."""
        if self.visibility == self.Visibility.PUBLISHED:
            return user.is_staff
        return self.owner_id == user.pk

    def allowed_cards(self):
        """Active cards this deck can hold.

        Published cards for a published deck, and the owner's private cards for
        a private one.
        """
        return Card.objects.filter(
            is_deprecated=False, visibility=self.visibility, owner=self.owner_id,
        )

    def add_cards(self, cards):
        """Add cards, or none of them if the deck can't hold one.

        Use this instead of ``deck.cards.add()``, which checks nothing.
        """
        ids = {card.pk for card in cards}
        with transaction.atomic():
            # Locked so that no card can be deprecated before it is added.
            allowed = self.allowed_cards().filter(pk__in=ids).order_by('pk')
            if len(allowed.select_for_update()) != len(ids):
                raise ValueError("This deck can't hold one of those cards.")
            self.cards.add(*ids)

    def __str__(self):
        return self.name


class DeckCard(models.Model):
    """A card's membership in a deck.

    An explicit model so that per-deck card data, such as a position, can be
    added later without rebuilding the relationship.
    """

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE)
    card = models.ForeignKey(Card, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['deck', 'card'],
                name='study_content_deckcard_unique',
            ),
        ]

    def __str__(self):
        return f'{self.deck}: {self.card}'
