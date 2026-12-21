from django.contrib import admin
from .models import Card, Tag

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
    ordering = ('name',)

@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ('id', 'question', 'author', 'length', 'grading_type', 'is_deprecated')
    list_filter = ('length', 'grading_type', 'is_deprecated')
    search_fields = ('question', 'answer')
    readonly_fields = ('created_at', 'updated_at')
    autocomplete_fields = ('tags',)

    # Editing these would contaminate completed and scheduled reviews, so they
    # can only be set when a card is created.
    locked_fields = ('question', 'answer', 'grading_type', 'grading_criteria')

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly_fields
        return (*readonly_fields, *self.locked_fields)
