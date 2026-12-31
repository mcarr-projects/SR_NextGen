from django.urls import path
from .views import (
    CardBrowseView,
    CardCreateView,
    CardDeprecateView,
    DeckDetailView,
    DeckManageView,
    PublishedCardBrowseView,
    PublishedCardCreateView,
    PublishedDeckManageView,
)

app_name = 'study_content'

urlpatterns = [
    path('cards/add_card/', CardCreateView.as_view(), name='add_card'),
    path('cards/card_browser/', CardBrowseView.as_view(), name='card_browse'),
    path('published/cards/', PublishedCardBrowseView.as_view(), name='published_cards'),
    path('published/cards/add/', PublishedCardCreateView.as_view(), name='add_published_card'),
    path('cards/<int:pk>/deprecate/', CardDeprecateView.as_view(), name='deprecate_card'),
    path('decks/', DeckManageView.as_view(), name='manage_decks'),
    path('published/decks/', PublishedDeckManageView.as_view(), name='published_decks'),
    path('decks/<int:pk>/', DeckDetailView.as_view(), name='deck_detail'),
]