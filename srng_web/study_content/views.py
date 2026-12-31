from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.views.generic import CreateView, DetailView, ListView
from .forms import CardCreationForm, DeckCardsForm, DeckNameForm
from .models import Card, Deck, Tag, normalize_tag_name

class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Send signed-out visitors to log in, and refuse other non-staff users."""

    def test_func(self):
        return self.request.user.is_staff

class YourCards:
    """The user's own private cards."""

    card_visibility = Card.Visibility.PRIVATE
    page_title = 'Your Cards'
    page_url_name = 'study_content:card_browse'
    add_title = 'Add Card'
    add_url_name = 'study_content:add_card'

class PublishedCards(StaffRequiredMixin):
    """Every published card, managed by staff."""

    card_visibility = Card.Visibility.PUBLISHED
    page_title = 'Published Cards'
    page_url_name = 'study_content:published_cards'
    add_title = 'Add Published Card'
    add_url_name = 'study_content:add_published_card'

class BaseCardCreateView(LoginRequiredMixin, CreateView):
    """Add a card. The page, not the form, decides whether it is published."""

    form_class = CardCreationForm
    template_name = 'study_content/add_card.html'

    def get_success_url(self):
        return reverse(self.add_url_name)

    def get_context_data(self, **kwargs):
        browse_url = reverse(self.page_url_name)
        return super().get_context_data(browse_url=browse_url, **kwargs)

    def form_valid(self,form):
        form.instance.created_by = self.request.user
        form.instance.visibility = self.card_visibility
        if self.card_visibility == Card.Visibility.PRIVATE:
            form.instance.owner = self.request.user

        with transaction.atomic():
            response = super().form_valid(form)
            form.save_tags()

        messages.success(self.request, 'Card Created')
        return response

class CardCreateView(YourCards, BaseCardCreateView):
    pass

class PublishedCardCreateView(PublishedCards, BaseCardCreateView):
    pass

class BaseCardBrowseView(LoginRequiredMixin, ListView):
    """List one kind of card, with tag choices taken from the same cards."""

    model = Card
    template_name = 'study_content/card_browser.html'
    context_object_name = 'cards'

    @property
    def show_deprecated(self):
        return self.request.GET.get('show_deprecated') == '1'

    def get_page_cards(self):
        """The cards on this page before any tag is selected."""
        cards = Card.objects.filter(visibility=self.card_visibility)
        if self.card_visibility == Card.Visibility.PRIVATE:
            cards = cards.filter(owner=self.request.user)
        if not self.show_deprecated:
            cards = cards.filter(is_deprecated=False)
        return cards

    @cached_property
    def selected_tags(self):
        """Requested tag names mapped to their tags, or None if unknown.

        A tag that no card on this page has counts as unknown, so the page
        doesn't confirm that it exists.

        Names match as they do when a card is created, so case and spacing
        don't matter, and are listed as the tag is spelled.
        """
        selected = {}
        for name in self.request.GET.getlist('tag'):
            name = normalize_tag_name(name)
            tag = Tag.objects.used_on(self.get_page_cards()).matching(name).first()
            selected[tag.name if tag else name] = tag
        return selected

    def get_queryset(self):
        cards = self.get_page_cards().prefetch_related('tags').order_by('id')
        for tag in self.selected_tags.values():
            if tag is None:
                return cards.none()
            cards = cards.filter(tags=tag)

        return cards.distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tags'] = Tag.objects.used_on(self.get_page_cards()).order_by('name')
        context['selected_tags'] = list(self.selected_tags)
        context['show_deprecated'] = self.show_deprecated
        context['page_url'] = reverse(self.page_url_name)
        context['add_url'] = reverse(self.add_url_name)
        return context

class CardBrowseView(YourCards, BaseCardBrowseView):
    pass

class PublishedCardBrowseView(PublishedCards, BaseCardBrowseView):
    pass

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

    def get_browse_url(self):
        """The page that lists this kind of card."""
        published = self.object.visibility == Card.Visibility.PUBLISHED
        return reverse((PublishedCards if published else YourCards).page_url_name)

    def get_context_data(self, **kwargs):
        return super().get_context_data(browse_url=self.get_browse_url(), **kwargs)

    def post(self, request, *args, **kwargs):
        self.object = card = self.get_object()
        if not card.is_deprecated:
            card.is_deprecated = True
            card.save(update_fields=['is_deprecated', 'updated_at'])
        messages.success(request, 'Card Deprecated')
        return redirect(self.get_browse_url())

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
            message = 'You already have a deck with this name.'
        form.add_error('name', message)
        return False
    return True

class YourDecks:
    """The user's own private decks."""

    deck_visibility = Deck.Visibility.PRIVATE
    page_title = 'Your Decks'
    page_url_name = 'study_content:manage_decks'

class PublishedDecks(StaffRequiredMixin):
    """Every published deck, managed by staff."""

    deck_visibility = Deck.Visibility.PUBLISHED
    page_title = 'Published Decks'
    page_url_name = 'study_content:published_decks'

class BaseDeckManageView(LoginRequiredMixin, CreateView):
    """List one kind of deck and create new ones of that kind."""

    form_class = DeckNameForm
    template_name = 'study_content/manage_decks.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        form.instance.visibility = self.deck_visibility
        if self.deck_visibility == Deck.Visibility.PRIVATE:
            form.instance.owner = self.request.user
        if not save_deck(form):
            return self.form_invalid(form)
        messages.success(self.request, 'Deck Created')
        return redirect(self.page_url_name)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        decks = Deck.objects.filter(visibility=self.deck_visibility)
        if self.deck_visibility == Deck.Visibility.PRIVATE:
            decks = decks.filter(owner=user)
        context['decks'] = decks.annotate(
            card_count=Count('cards', filter=Q(
                cards__in=Card.objects.visible_to(user),
                cards__is_deprecated=False,
            )),
        ).order_by(Lower('name'), 'id')
        return context

class DeckManageView(YourDecks, BaseDeckManageView):
    pass

class PublishedDeckManageView(PublishedDecks, BaseDeckManageView):
    pass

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
        # Other users can open a published deck, but not the page that lists it.
        published = self.object.visibility == Deck.Visibility.PUBLISHED
        context['list_page'] = (
            PublishedDecks if published and self.request.user.is_staff else YourDecks
        )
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
