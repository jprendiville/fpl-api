""" Module for Player views """
import logging

from bootstrap_modal_forms.generic import BSModalReadView
from django.core.paginator import Paginator
from django.db.models import F, Func
from django.shortcuts import render

from fpl.properties.properties import get_properties
from players.filters import PredictionEvaluatorFilter
from players.models import Player, PlayerPrediction

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

properties = get_properties()


class PlayerHistoryView(BSModalReadView):
    """ Class for Player History View Modal """

    model = Player
    pk_url_kwarg = 'pk'
    template_name = 'player-history.html'

    def get_queryset(self):
        """ Return the player """
        return super().get_queryset().filter(id=self.kwargs['pk'])


def prediction_evaluator(request):
    """ Respond to a request to display player data by Total Points """
    context = {}

    # Calculate accuracy. This will be where a players actual points >
    # predicted points
    total_count = PredictionEvaluatorFilter(
        request.GET,
        queryset=PlayerPrediction.latest_season().filter(finished=True)
    ).qs.count()
    accuracy = PredictionEvaluatorFilter(
        request.GET,
        queryset=PlayerPrediction.latest_season().filter(total_points__gte=
                            Func(F('prediction'), function='FLOOR'),
                                                 finished=True)
    ).qs.count()
    context['accuracy'] = accuracy
    context['total_count'] = total_count
    try:
        context['percent'] = round((accuracy / total_count) * 100,2)
    except ZeroDivisionError:
        context['percent'] = 0

    # Load the predictions
    filtered_players = PredictionEvaluatorFilter(
        request.GET,
        queryset=PlayerPrediction.latest_season().filter(finished=True).order_by('-prediction')
    )
    context['filtered_players'] = filtered_players

    # We want to seed the lowest and greatest values possible for fdr
    context['easiest'] = properties.fdr_easiest
    context['hardest'] = properties.fdr_hardest

    # Get this page and add the players upcomign fixtures
    paginated_filtered_players = Paginator(filtered_players.qs, properties.page_size)
    page_number = request.GET.get('page')
    player_page_obj = paginated_filtered_players.get_page(page_number)
    context['player_page_obj'] = player_page_obj

    return render(request, 'prediction-evaluator.html', context=context)




