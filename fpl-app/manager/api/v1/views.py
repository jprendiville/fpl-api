# views.py
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample, OpenApiParameter, extend_schema, inline_serializer
)
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet
from rest_framework.response import Response
from rest_framework import serializers, status
from rest_framework.decorators import action

from fpl.permissions import MaintenancePermission
from common.api.v1.views import properties
from common.models.event import Event
from common.utils import get_current_gameweek, get_last_completed_gameweek
from fpl.dataloader.load.load_managers import get_league_standings, \
    load_manager

from .serializers import (
    LeagueProgressionResponseSerializer, ManagerSerializer,
    ManagerLeaguesSerializer, ReloadLeagueSerializer,  # <-- add this import
)
from ...models import ClassicLeague, ClassicLeagueStandings


class ManagersViewSet(ViewSet):
    """
    GET /api/v1/managers/?ids=123,456
    GET /api/v1/managers/leagues/?ids=123,456
    GET /api/v1/managers/{id}/leagues/
    """

    @extend_schema(responses=inline_serializer("ManagerDefaults", fields={
        "manager_ids": serializers.ListField(child=serializers.CharField()),
    }))
    @action(detail=False, methods=["get"])
    def defaults(self, request):
        """Return configured manager IDs without loading any manager data."""
        ids = (part.strip() for part in properties.manager_ids.split(","))
        return Response({"manager_ids": list(dict.fromkeys(
            value for value in ids if value.isascii() and value.isdigit() and value.strip("0")
        ))})

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="ids",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
                description="Comma-separated manager IDs, e.g. `1162054`",
                examples=[OpenApiExample("Manager Id(s)", value="1162054")],
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def list(self, request):
        ids_param = request.query_params.get("ids", "").strip()
        if not ids_param:
            return Response({"results": []})

        try:
            ids = [int(x) for x in ids_param.split(",") if x.strip()]
        except ValueError:
            return Response(
                {"detail": "ids must be integers, comma-separated"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current_gw = get_current_gameweek()
        last_completed_gw = get_last_completed_gameweek()

        results = []
        for manager_id in ids:
            mgr = load_manager(
                manager_id,
                0,
                properties.number_of_gameweeks,
                current_gw,
                last_completed_gw,
            )
            results.append(ManagerSerializer(mgr).data)

        return Response({"results": results})

    # -------- NEW: leagues (collection) --------
    @extend_schema(
        operation_id="managers_leagues_list",
        parameters=[
            OpenApiParameter(
                name="ids",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
                description="Comma-separated manager IDs, e.g. `1162054`",
                examples=[OpenApiExample("Manager Id(s)", value="1162054,123456")],
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @action(detail=False, methods=["get"], url_path="leagues")
    def leagues(self, request):
        """
        GET /api/v1/managers/leagues/?ids=123,456
        Returns { "results": [ { information, manager_team, classic_leagues }, ... ] }
        """
        ids_param = request.query_params.get("ids", "").strip()
        if not ids_param:
            return Response({"results": []})

        try:
            ids = [int(x) for x in ids_param.split(",") if x.strip()]
        except ValueError:
            return Response(
                {"detail": "ids must be integers, comma-separated"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current_gw = get_current_gameweek()
        last_completed_gw = get_last_completed_gameweek()

        def to_leagues_payload(mgr):
            # Only surface the bits the leagues page needs
            payload = {
                "information": getattr(mgr, "information", None),
                "manager_team": getattr(mgr, "manager_team", None),
                "classic_leagues": getattr(mgr, "classic_leagues", []) or [],
            }
            return ManagerLeaguesSerializer(payload).data

        results = []
        for manager_id in ids:
            mgr = load_manager(
                manager_id,
                0,
                properties.number_of_gameweeks,
                current_gw,
                last_completed_gw,
            )
            results.append(to_leagues_payload(mgr))

        return Response({"results": results})

    # -------- NEW: leagues (per-manager) --------
    @extend_schema(
        operation_id="manager_leagues_detail",
        parameters=[OpenApiParameter("id", int, OpenApiParameter.PATH)],
        responses={200: ManagerLeaguesSerializer},
    )
    @action(detail=True, methods=["get"], url_path="leagues")
    def leagues_for_manager(self, request, pk: str = ""):
        """
        GET /api/v1/managers/{id}/leagues/
        Returns { information, manager_team, classic_leagues }
        """
        try:
            manager_id = int(pk)
        except ValueError:
            return Response(
                {"detail": "Invalid manager id"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current_gw = get_current_gameweek()
        last_completed_gw = get_last_completed_gameweek()

        mgr = load_manager(
            manager_id,
            0,
            properties.number_of_gameweeks,
            current_gw,
            last_completed_gw,
        )
        payload = {
            "information": getattr(mgr, "information", None),
            "manager_team": getattr(mgr, "manager_team", None),
            "classic_leagues": getattr(mgr, "classic_leagues", []) or [],
        }
        return Response(ManagerLeaguesSerializer(payload).data)


class ClassicLeagueReloadView(APIView):
    permission_classes = [MaintenancePermission]
    """
    POST /api/v1/reload-league/<league_id>/
    Body: { "manager_id": 1162054 }
    """
    @extend_schema(
        parameters=[OpenApiParameter("manager_id", int, description="Required if omitted from the body.")],
        request=inline_serializer("LeagueReload", fields={"manager_id": serializers.IntegerField(required=False)}),
        responses=inline_serializer("LeagueReloadResult", fields={
            "status": serializers.CharField(),
            "league_id": serializers.IntegerField(),
            "manager_id": serializers.IntegerField(),
            "events_processed": serializers.IntegerField(),
        }),
    )
    def post(self, request, league_id: int):
        manager_id = request.data.get("manager_id") or request.query_params.get("manager_id")
        if not manager_id:
            return Response({"detail": "manager_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            manager_id = int(manager_id)
        except ValueError:
            return Response({"detail": "manager_id must be an integer"}, status=status.HTTP_400_BAD_REQUEST)

        events = Event.objects.filter(finished=True, data_checked=True).order_by("id")
        ClassicLeagueStandings.objects.filter(league_id=league_id).delete()
        for ev in events:
            get_league_standings(league_id, manager_id, ev)

        return Response(
            {
                "status": "ok",
                "league_id": league_id,
                "manager_id": manager_id,
                "events_processed": events.count(),
            },
            status=status.HTTP_200_OK,
        )

class LeagueProgressionView(APIView):
    """
    GET /api/v1/league-progression/<league_id>/?limit=20
    Returns:
        {
          "league_name": "...",
          "frames": [
            { "gameweek": 1, "standings": [ { "player_name": "...", "total": 42 }, ... ] },
            ...
          ],
          "players_to_show": 20
        }
    """

    @extend_schema(
        parameters=[
            OpenApiParameter(name="limit", type=OpenApiTypes.INT, required=False,
                             description="Top N players per gameweek (default from properties)"),
        ],
        responses={200: LeagueProgressionResponseSerializer},
        summary="Progression frames for a league (top N per gameweek)"
    )
    def get(self, request, league_id: int):
        # league name
        league_name = (
                          ClassicLeague.objects
                          .filter(league_id=league_id)
                          .values_list("name", flat=True)
                          .first()
                      ) or ""

        # limit (top N per GW)
        try:
            limit = int(request.query_params.get("limit", "") or 0)
        except ValueError:
            limit = 0
        if limit <= 0:
            limit = getattr(properties, "progression_players_to_show", 20)

        # standings per GW
        qs = (
            ClassicLeagueStandings.objects
            .filter(league_id=league_id)
            .order_by("gameweek", "player_name")
            .values("gameweek", "player_name", "total")
        )

        # Build frames: {gw: [{player_name, total}, ...]}
        frames_dict: dict[int, list[dict]] = {}
        for row in qs:
            gw = int(row["gameweek"])
            frames_dict.setdefault(gw, []).append({
                "player_name": row["player_name"],
                "total": int(row["total"] or 0),
            })

        # Per frame, take top N by total, then sort descending by total
        frames = []
        for gw in sorted(frames_dict.keys()):
            standings = frames_dict[gw]
            standings.sort(key=lambda r: r["total"], reverse=True)
            frames.append({
                "gameweek": gw,
                "standings": standings[:limit],
            })

        payload = {
            "league_name": league_name,
            "frames": frames,
            "players_to_show": limit,
        }
        return Response(payload, status=status.HTTP_200_OK)
