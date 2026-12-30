from collections import defaultdict
from datetime import UTC, datetime

from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from fpl.properties.properties import get_properties
from players.models.player_history import PlayerHistory
from players.models.player_prediction import PlayerPrediction


def comparison(prediction, matches):
    player = prediction.player
    return {
        "id": player.pk,
        "name": player.web_name,
        "team": player.player_team.short_name,
        "team_id": player.player_team_id,
        "type": player.player_type.singular_name_short,
        "type_id": player.player_type_id,
        "now_cost": player.now_cost,
        "total_points": player.total_points,
        "form": player.form,
        "vapm": player.vapm,
        "ep_next": player.ep_next,
        "minutes": (sum(m.minutes for m in matches)
                    if matches and all(m.minutes is not None for m in matches) else None),
        "fixtures": [
            {
                "opponent": m.opponent.short_name if m.opponent_id else None,
                "home": bool(m.was_home),
                "home_score": m.team_h_score,
                "away_score": m.team_a_score,
            }
            for m in matches or [prediction]
        ],
        "predicted": float(prediction.prediction),
        "actual": prediction.total_points,
        "difference": float(prediction.total_points - prediction.prediction),
    }


class PredictionEvaluatorView(APIView):
    @extend_schema(
        parameters=[OpenApiParameter("gameweek", int, description="Defaults to the latest completed week.")],
        responses=inline_serializer("PredictionEvaluation", fields={
            "weeks": serializers.ListField(child=serializers.IntegerField()),
            "gameweek": serializers.IntegerField(allow_null=True),
            "default_minutes": serializers.IntegerField(),
            "page_size": serializers.IntegerField(min_value=1),
            "default_actual": serializers.IntegerField(),
            "players": serializers.ListField(child=serializers.DictField()),
        }),
    )
    def get(self, request):
        predictions = PlayerPrediction.latest_season().filter(
            finished=True, gameweek__finished=True,
            prediction__isnull=False, total_points__isnull=False,
        )
        weeks = list(predictions.order_by("-gameweek_id").values_list(
            "gameweek_id", flat=True
        ).distinct())
        requested = request.query_params.get("gameweek")
        if requested is not None and requested not in map(str, weeks):
            return Response({"detail": "Select an available completed gameweek."}, status=400)
        properties = get_properties()
        defaults = {
            "default_minutes": properties.minutes_played,
            "page_size": properties.page_size,
            "default_actual": properties.minimum_actual,
        }
        if not weeks:
            return Response({"weeks": [], "gameweek": None, "players": [], **defaults})

        week = int(requested) if requested else weeks[0]
        rows = list(predictions.filter(gameweek_id=week).select_related(
            "player__player_team", "player__player_type", "opponent"
        ).order_by("element"))
        year = rows[0].season_id
        history = PlayerHistory.objects.filter(
            round=week,
            kickoff_time__gte=datetime(year - 1, 7, 1, tzinfo=UTC),
            kickoff_time__lt=datetime(year, 7, 1, tzinfo=UTC),
        ).select_related("opponent").order_by("kickoff_time")
        matches = defaultdict(list)
        for match in history:
            matches[match.element].append(match)
        return Response({
            **defaults,
            "weeks": weeks,
            "gameweek": week,
            "players": [comparison(row, matches[row.element]) for row in rows],
        })
