from django.urls import path, include
from rest_framework.routers import DefaultRouter

from common.api.v1.views import EventViewSet
from players.api.v1.evaluator import PredictionEvaluatorView
from manager.api.v1.planner import PlannerView, PreviewView
from manager.api.v1.standings import LeagueStandingsView
from manager.api.v1.views import ClassicLeagueReloadView, \
    LeagueProgressionView, ManagersViewSet
from players.api.v1.views import DefenceViewSet, ElementTypeViewSet, \
    PlayerHistoryViewSet, PlayerPredictionHistoryViewSet, PlayerViewSet, \
    PredictionsViewSet, PriceChangesViewSet, \
    TransfersInViewSet, \
    TransfersOutViewSet
from settings.api.v1.views import PlayerStatusSettingsView
from settings.api.v1.admin_actions import AdminActionsView
from teams.api.v1.views import FdrViewSet, LeagueTableViewSet, TeamViewSet
from teams.api.v1.live_fixtures import LiveFixturesView

router = DefaultRouter()
router.register(r"players", PlayerViewSet, basename="players")
router.register("price-changes", PriceChangesViewSet, basename="price-changes")
router.register(r"defence", DefenceViewSet, basename="defence")
router.register("transfers-in", TransfersInViewSet, basename="transfers-in")
router.register("transfers-out", TransfersOutViewSet, basename="transfers-out")
router.register("predictions", PredictionsViewSet, basename="predictions")
router.register(r"teams", TeamViewSet, basename="teams")
router.register(r"element-types", ElementTypeViewSet, basename="element-types")
router.register(r"events", EventViewSet, basename="event")
router.register(r"fdr", FdrViewSet, basename="fdr")
router.register(r"league-table", LeagueTableViewSet, basename="league-table")
router.register(r"managers", ManagersViewSet, basename="managers"),
player_history_list = PlayerHistoryViewSet.as_view({'get': 'list'})
prediction_history_list = PlayerPredictionHistoryViewSet.as_view({'get': 'list'})

urlpatterns = [
    path('', include(router.urls)),
    path("transfer-planner/preview/", PreviewView.as_view(), name="planner-preview"),
    path("transfer-planner/<int:manager_id>/", PlannerView.as_view(), name="transfer-planner"),
    path("prediction-evaluator/", PredictionEvaluatorView.as_view(), name="prediction-evaluator"),
    path("live-fixtures/", LiveFixturesView.as_view(), name="live-fixtures"),
    path('players/<int:player_id>/player-history/', player_history_list, name='player-history-by-player'),
    path('predictions/<int:player_id>/player-history/', prediction_history_list, name='prediction-history-by-player'),
    path("reload-league/<int:league_id>/", ClassicLeagueReloadView.as_view(), name="reload-league"),
    path("standings/<int:league_id>/", LeagueStandingsView.as_view(), name="standings"),
    path("live/<int:league_id>/", LeagueStandingsView.as_view(live=True), name="live"),
    path("league-progression/<int:league_id>/", LeagueProgressionView.as_view(), name="league-progression"),
    path("settings/player-status/", PlayerStatusSettingsView.as_view(), name="player-status"),
    path("settings/admin-actions/", AdminActionsView.as_view(), name="admin-actions"),
]
