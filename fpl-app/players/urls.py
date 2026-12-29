""" Module for Player urls """

from django.urls import path

from . import views

urlpatterns = [
    path('price-changes', views.price_changes, name='price-changes'),
    path('prediction-evaluator', views.prediction_evaluator, name='prediction-evaluator'),
    path('player-history/<int:pk>', views.PlayerHistoryView.as_view(), name='player-history'),
]
