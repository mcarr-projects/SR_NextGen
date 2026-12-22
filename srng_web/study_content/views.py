from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView
from .forms import CardCreationForm, DeckCardsForm, DeckCreationForm
from .models import Card, Deck, Tag

class CardCreateView(LoginRequiredMixin, CreateView):
    form_class = CardCreationForm
    template_name = 'study_content/add_card.html'
    success_url = reverse_lazy('study_content:add_card')

    def form_valid(self,form):
        form.instance.author = self.request.user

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

    def get_queryset(self):
        cards = Card.objects.prefetch_related('tags').order_by('id')

        if not self.show_deprecated:
            cards = cards.filter(is_deprecated=False)

        for name in self.request.GET.getlist('tag'):
            cards = cards.filter(tags__name=name)

        return cards.distinct()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tags'] = Tag.objects.order_by('name')
        context['selected_tags'] = self.request.GET.getlist('tag')
        context['show_deprecated'] = self.show_deprecated
        return context

class CardDeprecateView(LoginRequiredMixin, DetailView):
    """Confirm (GET) and deprecate (POST) a card. Only its author or staff may do so."""

    model = Card
    template_name = 'study_content/deprecate_card.html'
    context_object_name = 'card'

    def get_object(self, queryset=None):
        card = super().get_object(queryset)
        user = self.request.user
        if not (user.is_staff or card.author_id == user.pk):
            raise PermissionDenied
        return card

    def post(self, request, *args, **kwargs):
        card = self.get_object()
        if not card.is_deprecated:
            card.is_deprecated = True
            card.save(update_fields=['is_deprecated', 'updated_at'])
        messages.success(request, 'Card Deprecated')
        return redirect('study_content:card_browse')

class DeckManageView(LoginRequiredMixin, CreateView):
    """List the signed-in user's decks and create new ones."""

    form_class = DeckCreationForm
    template_name = 'study_content/manage_decks.html'
    success_url = reverse_lazy('study_content:manage_decks')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            # The unique constraint is the only definition of a duplicate name.
            form.add_error('name', 'You already have a deck with this name.')
            return self.form_invalid(form)

        messages.success(self.request, 'Deck Created')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['decks'] = self.request.user.decks.annotate(
            card_count=Count('cards', filter=Q(cards__is_deprecated=False)),
        ).order_by(Lower('name'))
        return context

class DeckEditView(LoginRequiredMixin, DetailView):
    """Show one of the user's own decks and add or remove its cards."""

    template_name = 'study_content/edit_deck.html'
    context_object_name = 'deck'

    def get_queryset(self):
        return Deck.objects.filter(owner=self.request.user)

    def get_used_cards(self):
        return self.object.cards.filter(is_deprecated=False).order_by('id')

    def get_available_cards(self):
        return Card.objects.filter(is_deprecated=False).exclude(
            pk__in=self.object.cards.values('pk'),
        ).order_by('id')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['used_cards'] = self.get_used_cards()
        context['available_cards'] = self.get_available_cards()
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        removing = request.POST.get('action') == 'remove'
        queryset = self.get_used_cards() if removing else self.get_available_cards()
        form = DeckCardsForm(request.POST, queryset=queryset)

        if not form.is_valid():
            for error in form.errors['cards']:
                messages.error(request, error)
        elif removing:
            self.object.cards.remove(*form.cleaned_data['cards'])
            messages.success(request, 'Cards Removed')
        else:
            self.object.cards.add(*form.cleaned_data['cards'])
            messages.success(request, 'Cards Added')

        return redirect('study_content:edit_deck', self.object.pk)
