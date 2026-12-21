from django.urls import path
from .views import CardBrowseView, CardCreateView, CardDeprecateView

app_name = 'study_content'

urlpatterns = [
    path('cards/add_card/', CardCreateView.as_view(), name='add_card'),
    path('cards/card_browser/', CardBrowseView.as_view(), name='card_browse'),
    path('cards/<int:pk>/deprecate/', CardDeprecateView.as_view(), name='deprecate_card'),
]