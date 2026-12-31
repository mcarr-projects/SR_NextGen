from django.contrib import admin
from .models import Card, Deck, DeckCard, Tag

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
    ordering = ('name',)

@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'question', 'author', 'owner', 'visibility', 'length', 'grading_type',
        'is_deprecated',
    )
    list_filter = (
        'visibility', 'is_deprecated', 'length', 'grading_type',
        ('owner', admin.RelatedOnlyFieldListFilter),
    )
    search_fields = ('question', 'answer')
    readonly_fields = (
        'co_authors', 'parent_card', 'previous_revision', 'created_at', 'updated_at',
    )
    autocomplete_fields = ('tags',)

    # These can only be set when a card is created. Editing the content would
    # contaminate completed and scheduled reviews, and the author is a permanent
    # record of who wrote the card. Changing visibility would expose a private
    # card or break the copies of a published one.
    locked_fields = (
        'author', 'visibility', 'question', 'answer', 'grading_type',
        'grading_criteria',
    )

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly_fields
        readonly_fields = (*readonly_fields, *self.locked_fields)
        # A new owner would leave the card in the previous owner's decks.
        if obj.visibility == Card.Visibility.PRIVATE:
            readonly_fields += ('owner',)
        return readonly_fields


class DeckCardInline(admin.TabularInline):
    model = DeckCard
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
        # The author is a permanent record of who made the deck.
        return readonly_fields if obj is None else (*readonly_fields, 'author')
