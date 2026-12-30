""" Filters for prediction evaluation """
from django_filters import FilterSet, NumberFilter, \
    ModelChoiceFilter

from common.models.event import Event
from players.models import PlayerPrediction


class PredictionEvaluatorFilter(FilterSet):
    """ Filter used on the prediction page to select by prediction or total points """
    gameweek = ModelChoiceFilter(queryset=Event.objects.filter(finished=True)
                                 .order_by('-id'), label='Select Gameweek')
    prediction = NumberFilter(field_name='prediction', lookup_expr='gte')
    total_points = NumberFilter(field_name='total_points', lookup_expr='gte')

    class Meta:
        """ Meta class to define the model and fields used for the Filter """
        model = PlayerPrediction
        fields = ['season', 'gameweek', 'prediction', 'player__player_type',
                  'player__player_team']
