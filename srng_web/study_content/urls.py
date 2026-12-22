from django.urls import path
from .views import (
    CardBrowseView,
    CardCreateView,
    CardDeprecateView,
    DeckDetailView,
    DeckManageView,
)

app_name = 'study_content'

urlpatterns = [
    path('cards/add_card/', CardCreateView.as_view(), name='add_card'),
    path('cards/card_browser/', CardBrowseView.as_view(), name='card_browse'),
    path('cards/<int:pk>/deprecate/', CardDeprecateView.as_view(), name='deprecate_card'),
    path('decks/', DeckManageView.as_view(), name='manage_decks'),
    path('decks/<int:pk>/', DeckDetailView.as_view(), name='deck_detail'),
]