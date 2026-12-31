import csv
from django import forms
from .models import Card, Deck, Tag, normalize_tag_name

class CardCreationForm(forms.ModelForm):
    tag_names = forms.CharField(
        required=False,
        label='Tags',
        help_text='Separate tags with commas.',
    )

    class Meta:
        model = Card
        fields = (
            'question',
            'answer',
            'length',
            'grading_type',
            'grading_criteria',
            'llm_grading_info',
            'visibility',
        )
        help_texts = {
            'visibility': 'Everyone can see a published card. '
                          'This cannot be changed after the card is created.',
        }
        widgets = {
            'question': forms.Textarea(attrs={'rows': 4}),
            'answer': forms.Textarea(attrs={'rows': 6}),
            'grading_criteria': forms.Textarea(attrs={'rows': 4}),
            'llm_grading_info': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Only staff can publish. Without the field, a submitted value is
        # ignored and the card keeps the private default.
        if not user.is_staff:
            del self.fields['visibility']

    def clean_tag_names(self):
        try:
            names = next(csv.reader(
                [self.cleaned_data['tag_names']],
                strict=True,
                skipinitialspace=True,
            ))
        except csv.Error:
            raise forms.ValidationError('Enter valid comma-separated tags.')

        # Exact duplicates only. Case-insensitive matching is left to
        # Tag.objects (the database's LOWER()), so this form can't disagree
        # with the unique constraint; save_tags() collapses the rest.
        names = list(dict.fromkeys(
            normalize_tag_name(name) for name in names if name.strip()
        ))
        max_length = Tag._meta.get_field('name').max_length
        if any(len(name) > max_length for name in names):
            raise forms.ValidationError(
                f'Each tag must be at most {max_length} characters.'
            )
        return names

    def save_tags(self):
        tags = {}
        for name in self.cleaned_data['tag_names']:
            tag = Tag.objects.get_or_create_normalized(name)[0]
            tags.setdefault(tag.pk, tag)
        self.instance.tags.set(tags.values())


class DeckNameForm(forms.ModelForm):
    class Meta:
        model = Deck
        fields = ('name',)
        labels = {'name': 'Deck name'}


class DeckCardsForm(forms.Form):
    """Pick one or more cards from ``queryset``."""

    cards = forms.ModelMultipleChoiceField(
        queryset=Card.objects.none(),
        error_messages={
            'required': 'Select at least one card.',
            'invalid_choice': 'One of those cards is no longer available. Try again.',
        },
    )

    def __init__(self, *args, queryset, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cards'].queryset = queryset
