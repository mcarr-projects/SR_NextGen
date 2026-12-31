from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.functional import cached_property
from django.views.generic import CreateView, DetailView, ListView
from .forms import CardCreationForm, DeckCardsForm, DeckNameForm
from .models import Card, Deck, Tag, normalize_tag_name

class CardCreateView(LoginRequiredMixin, CreateView):
    form_class = CardCreationForm
    template_name = 'study_content/add_card.html'
    success_url = reverse_lazy('study_content:add_card')

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self,form):
        form.instance.author = self.request.user
        if form.instance.visibility == Card.Visibility.PRIVATE:
            form.instance.owner = self.request.user

        with transaction.atomic():
            response = super().form_valid(form)
            form.save_tags()

        messages.success(self.request, 'Card Created')
        return response

class CardBrowseView(LoginRequiredMixin, ListView):
    model = Card
    template_name = 'study_content/card_browser.html'
    context_object_name = 'cards'

    @property
    def show_deprecated(self):
        return self.request.GET.get('show_deprecated') == '1'

    @cached_property
    def selected_tags(self):
        """Requested tag names mapped to their tags, or None if unknown.

        A tag the user can't see counts as unknown, so the page doesn't
        confirm that it exists.

        Names match as they do when a card is created, so case and spacing
        don't matter, and are listed as the tag is spelled.
        """
        selected = {}
        for name in self.request.GET.getlist('tag'):
            name = normalize_tag_name(name)
            tag = Tag.objects.visible_to(self.request.user).matching(name).first()
            selected[tag.name if tag else name] = tag
        return selected

    def get_queryset(self):
        cards = Card.objects.visible_to(self.request.user).prefetch_related(
            'tags',
        ).order_by('id')

        if not self.show_deprecated:
            cards = cards.filter(is_deprecated=False)

        for tag in self.selected_tags.values():
            if tag is None:
                return cards.none()
            cards = cards.filter(tags=tag)

        return cards.distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for card in context['cards']:
            card.can_deprecate = card.can_be_managed_by(self.request.user)
        context['tags'] = Tag.objects.visible_to(self.request.user).order_by('name')
        context['selected_tags'] = list(self.selected_tags)
        context['show_deprecated'] = self.show_deprecated
        return context

class CardDeprecateView(LoginRequiredMixin, DetailView):
    """Confirm (GET) and deprecate (POST) a card.

    A card the user can't see is not found, so its ID reveals nothing.
    """

    template_name = 'study_content/deprecate_card.html'
    context_object_name = 'card'

    def get_queryset(self):
        return Card.objects.visible_to(self.request.user)

    def get_object(self, queryset=None):
        card = super().get_object(queryset)
        if not card.can_be_managed_by(self.request.user):
            raise PermissionDenied
        return card

    def post(self, request, *args, **kwargs):
        card = self.get_object()
        if not card.is_deprecated:
            card.is_deprecated = True
            card.save(update_fields=['is_deprecated', 'updated_at'])
        messages.success(request, 'Card Deprecated')
        return redirect('study_content:card_browse')

def save_deck(form):
    """Save a deck name form, reporting a duplicate name as a form error.

    The unique constraints are the only definition of a duplicate name.
    """
    try:
        with transaction.atomic():
            form.save()
    except IntegrityError:
        if form.instance.visibility == Deck.Visibility.PUBLISHED:
            message = 'A published deck with this name already exists.'
        else:
            message = "This deck's owner already has a deck with this name."
        form.add_error('name', message)
        return False
    return True

class DeckManageView(LoginRequiredMixin, CreateView):
    """List the decks the user can see. Staff can also create new ones."""

    form_class = DeckNameForm
    template_name = 'study_content/manage_decks.html'

    def post(self, request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.author = self.request.user
        if form.instance.visibility == Deck.Visibility.PRIVATE:
            form.instance.owner = self.request.user
        if not save_deck(form):
            return self.form_invalid(form)
        messages.success(self.request, 'Deck Created')
        return redirect('study_content:manage_decks')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['decks'] = Deck.objects.visible_to(user).annotate(
            card_count=Count('cards', filter=Q(
                cards__in=Card.objects.visible_to(user),
                cards__is_deprecated=False,
            )),
        ).order_by(Lower('name'), 'id')
        return context

class DeckDetailView(LoginRequiredMixin, DetailView):
    """Show a deck. Users who can edit it can also rename it and change its cards."""

    template_name = 'study_content/deck_detail.html'
    context_object_name = 'deck'

    def get_queryset(self):
        return Deck.objects.visible_to(self.request.user)

    def get_used_cards(self):
        return self.object.cards.visible_to(self.request.user).filter(
            is_deprecated=False,
        ).order_by('id')

    def get_available_cards(self):
        """Cards the deck can hold and doesn't yet, if the user can see them."""
        return self.object.allowed_cards().visible_to(self.request.user).exclude(
            pk__in=self.object.cards.values('pk'),
        ).order_by('id')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['used_cards'] = self.get_used_cards()
        context['can_edit'] = self.object.can_be_edited_by(self.request.user)
        if context['can_edit']:
            context['available_cards'] = self.get_available_cards()
            context['name_form'] = DeckNameForm(instance=self.object)
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not self.object.can_be_edited_by(request.user):
            raise PermissionDenied

        action = request.POST.get('action')
        if action == 'rename':
            form = DeckNameForm(request.POST, instance=self.object)
            saved = form.is_valid() and save_deck(form)
            success = 'Deck Renamed'
        elif action == 'remove':
            form = DeckCardsForm(request.POST, queryset=self.get_used_cards())
            saved = form.is_valid()
            if saved:
                self.object.cards.remove(*form.cleaned_data['cards'])
            success = 'Cards Removed'
        elif action == 'add':
            form = DeckCardsForm(request.POST, queryset=self.get_available_cards())
            saved = form.is_valid()
            if saved:
                try:
                    self.object.add_cards(form.cleaned_data['cards'])
                except ValueError:
                    # A card was deprecated after the form checked it.
                    form.add_error('cards', form.fields['cards'].error_messages['invalid_choice'])
                    saved = False
            success = 'Cards Added'
        else:
            return HttpResponseBadRequest('Unknown deck action.')

        if saved:
            messages.success(request, success)
        else:
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
        return redirect('study_content:deck_detail', self.object.pk)
