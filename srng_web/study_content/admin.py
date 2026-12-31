from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms import BaseInlineFormSet
from .models import Card, CardCoAuthor, Deck, DeckCard, Tag

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
    ordering = ('name',)

class CardCoAuthorFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        # The database can't check this, because it involves two tables.
        for form in self.forms:
            data = getattr(form, 'cleaned_data', {})
            user = data.get('user')
            if user and not data.get('DELETE') and user.pk == self.instance.author_id:
                raise ValidationError("A card's author can't also be a co-author.")


class CardCoAuthorInline(admin.TabularInline):
    model = CardCoAuthor
    formset = CardCoAuthorFormSet
    extra = 0
    verbose_name = 'co-author'
    verbose_name_plural = 'co-authors'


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
    readonly_fields = ('parent_card', 'previous_revision', 'created_at', 'updated_at')
    autocomplete_fields = ('tags',)
    inlines = (CardCoAuthorInline,)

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
        # Admins can correct a card's author. Other code can't change it.
        obj.save(allow_changes_to=('author_id',))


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

    def save_model(self, request, obj, form, change):
        # Admins can correct a deck's author. Other code can't change it.
        obj.save(allow_changes_to=('author_id',))
