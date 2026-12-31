from django.contrib import admin
from django.forms import BaseInlineFormSet
from .models import Card, Deck, DeckCard, Tag

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
    ordering = ('name',)

@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'question', 'created_by', 'owner', 'visibility', 'length', 'grading_type',
        'is_deprecated',
    )
    list_filter = (
        'visibility', 'is_deprecated', 'length', 'grading_type',
        ('owner', admin.RelatedOnlyFieldListFilter),
    )
    search_fields = ('question', 'answer')
    readonly_fields = (
        'created_by', 'co_authors', 'parent_card', 'previous_revision', 'created_at',
        'updated_at',
    )
    autocomplete_fields = ('tags',)

    # These can only be set when a card is created. Editing the content would
    # contaminate completed and scheduled reviews. Changing visibility would
    # expose a private card or break the copies of a published one. A new owner
    # would leave the card in the previous owner's decks.
    locked_fields = (
        'owner', 'visibility', 'question', 'answer', 'grading_type',
        'grading_criteria',
    )

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly_fields
        return (*readonly_fields, *self.locked_fields)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class DeckCardFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        deck = self.instance
        if deck.visibility == Deck.Visibility.PUBLISHED:
            message = 'Choose an active published card.'
        else:
            message = "Choose one of the deck owner's active private cards."
        for form in self.forms:
            card = getattr(form, 'cleaned_data', {}).get('card')
            # A card already in the deck may have been deprecated since. Keep it.
            if (
                card and 'card' in form.changed_data and not form.cleaned_data.get('DELETE')
                and not deck.allowed_cards().filter(pk=card.pk).exists()
            ):
                form.add_error('card', message)


class DeckCardInline(admin.TabularInline):
    model = DeckCard
    formset = DeckCardFormSet
    autocomplete_fields = ('card',)
    extra = 0


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'author', 'owner', 'visibility')
    list_filter = ('visibility', ('owner', admin.RelatedOnlyFieldListFilter))
    search_fields = ('name', 'owner__email')
    readonly_fields = ('source_deck', 'created_at', 'updated_at')
    inlines = (DeckCardInline,)

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        # Set only when a deck is created. See Deck.FIXED_FIELDS.
        return readonly_fields if obj is None else (*readonly_fields, 'owner', 'visibility')

    def save_model(self, request, obj, form, change):
        # Admins can correct a deck's author. Other code can't change it.
        obj.save(allow_changes_to=('author_id',))
