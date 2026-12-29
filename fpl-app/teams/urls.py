""" Module for Player urls """

from django.urls import path

from . import views

urlpatterns = [
    path('live-fixtures', views.live_fixtures, name='live-fixtures'),
]
