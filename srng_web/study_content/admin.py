from django.contrib import admin
from .models import Card, Deck, DeckCard, Tag

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
    ordering = ('name',)

@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ('id', 'question', 'author', 'owner', 'length', 'grading_type', 'is_deprecated')
    list_filter = ('length', 'grading_type', 'is_deprecated')
    search_fields = ('question', 'answer')
    # Visibility stays read-only until private cards are actually hidden from
    # other users. Setting it now would promise privacy that doesn't exist.
    readonly_fields = (
        'co_authors', 'visibility', 'parent_card', 'previous_revision',
        'created_at', 'updated_at',
    )
    autocomplete_fields = ('tags',)

    # These can only be set when a card is created. Editing the content would
    # contaminate completed and scheduled reviews, and the author is a permanent
    # record of who wrote the card.
    locked_fields = ('author', 'question', 'answer', 'grading_type', 'grading_criteria')

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly_fields
        return (*readonly_fields, *self.locked_fields)


class DeckCardInline(admin.TabularInline):
    model = DeckCard
    autocomplete_fields = ('card',)
    extra = 0


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'owner', 'visibility')
    list_filter = ('visibility',)
    search_fields = ('name', 'owner__email')
    readonly_fields = ('source_deck', 'created_at', 'updated_at')
    inlines = (DeckCardInline,)
