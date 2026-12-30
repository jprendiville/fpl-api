from drf_spectacular.utils import extend_schema
from rest_framework import viewsets, filters as drf_filters
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.response import Response

from teams.models import Team
from utils.sql_utils import get_league_table_by_gameweek
from .serializers import LeagueTableQuerySerializer, LeagueTableSerializer, TeamFdrSerializer, \
    TeamSerializer

class TeamViewSet(viewsets.ReadOnlyModelViewSet):
    """
    /api/v1/teams/ (list)
    /api/v1/teams/{id}/ (detail)
    """
    queryset = Team.objects.all().order_by("short_name")
    serializer_class = TeamSerializer

    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    pagination_class = None


class FdrViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Endpoints:
      - GET /api/v1/fdr/         (list of teams with next_games)
      - GET /api/v1/fdr/{id}/    (single team with next_games)
    """
    queryset = Team.objects.all().order_by("name")
    serializer_class = TeamFdrSerializer
    pagination_class = None

class LeagueTableViewSet(viewsets.ViewSet):
    """
    Endpoints:
      - GET /api/v1/league-table/
      - GET /api/v1/league-table/?gameweek=5
      - GET /api/v1/league-table/?event_date=2025-09-01
    """

    @extend_schema(parameters=[LeagueTableQuerySerializer], responses=LeagueTableSerializer(many=True))
    def list(self, request, *args, **kwargs):
        query = LeagueTableQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        league_table = get_league_table_by_gameweek(
            query.validated_data.get("gameweek"), query.validated_data.get("event_date")
        )

        serializer = LeagueTableSerializer(league_table, many=True)
        return Response(serializer.data)
