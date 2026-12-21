from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView
from .forms import CardCreationForm
from .models import Card, Tag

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
