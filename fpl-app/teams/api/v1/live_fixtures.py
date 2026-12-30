"""Read the current FPL match feed without writing provisional scores to history."""
import logging
from collections import defaultdict

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from requests import RequestException
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from common.models.event import Event
from common.models.fixture import Fixture
from common.models.fixture_stats import FixtureStats
from fpl.properties.properties import get_properties
from players.models import Player
from teams.models import Team
from utils.custom_requests import CustomSession

logger = logging.getLogger(__name__)


class FixtureQuery(serializers.Serializer):
    gameweek = serializers.IntegerField(min_value=1, max_value=38, required=False)


class MatchSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    kickoff_time = serializers.DateTimeField(allow_null=True)
    minutes = serializers.IntegerField(allow_null=True)
    team_h = serializers.IntegerField()
    team_a = serializers.IntegerField()
    team_h_score = serializers.IntegerField(allow_null=True)
    team_a_score = serializers.IntegerField(allow_null=True)
    started = serializers.BooleanField(allow_null=True)
    finished = serializers.BooleanField(allow_null=True)
    finished_provisional = serializers.BooleanField(allow_null=True)


def add_stat(groups, identifier, side, name, value):
    if value > 0:
        group = groups.setdefault(identifier, {"identifier": identifier, "home": [], "away": []})
        group[side].append({"name": name, "value": value})


def saved_matches(week):
    matches = list(Fixture.objects.filter(event=week).values(*MatchSerializer().fields))
    stats = defaultdict(dict)
    for fixture_id, identifier, side, name, value in FixtureStats.objects.filter(
        fixture__event=week
    ).values_list("fixture_id", "identifier", "home_or_away", "player__web_name", "value"):
        add_stat(stats[fixture_id], identifier, side, name, value)
    for match in matches:
        match["stats"] = list(stats[match["id"]].values())
    return matches


def fetch_matches(week):
    config = get_properties()
    with CustomSession() as session:
        response = session.custom_request("GET", config.base_url + config.fixtures_url,
                                          params={"event": week}, timeout=10)
        response.raise_for_status()
        feed = response.json()
    serializer = MatchSerializer(data=feed, many=True)
    if not feed or not serializer.is_valid() or any(m["event"] != week for m in feed):
        raise ValueError("Invalid fixture feed")
    names = dict(Player.objects.values_list("id", "web_name"))
    matches = serializer.validated_data
    for match, source in zip(matches, feed):
        groups = {}
        for group in source["stats"]:
            for key, side in (("h", "home"), ("a", "away")):
                for stat in group[key]:
                    player = stat["element"]
                    add_stat(groups, group["identifier"], side,
                             names.get(player, f"Player {player}"), stat["value"])
        match["stats"] = list(groups.values())
    return matches


def current_matches(week):
    key = f"live-fixtures:{week}"
    snapshot = cache.get(key)
    if snapshot is None:
        try:
            snapshot = (fetch_matches(week), timezone.now(), False)
            cache.set(key + ":last", snapshot, 6 * 3600)
        except (RequestException, PermissionDenied, ValueError, KeyError, TypeError):
            logger.warning("Fixture feed unavailable for GW%s", week, exc_info=True)
            last = cache.get(key + ":last")
            snapshot = (last[0], last[1], True) if last else (saved_matches(week), None, True)
        cache.set(key, snapshot, 45)
    return snapshot


class LiveFixturesView(APIView):
    @extend_schema(parameters=[FixtureQuery], responses=dict)
    def get(self, request):
        """Return fixtures with home and away stats, defaulting to the current gameweek."""
        query = FixtureQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        events = list(Event.objects.order_by("id").values("id", "is_current", "is_next", "finished"))
        weeks = [e["id"] for e in events]
        current = next((e for e in events if e["is_current"]), None)
        default = current or next((e for e in events if e["is_next"]), None)
        week = query.validated_data.get("gameweek", default["id"] if default else next(
            (e["id"] for e in reversed(events) if e["finished"]), None))
        if week is not None and week not in weeks:
            return Response({"detail": "Unknown gameweek."}, status=400)
        active = bool(current and current["id"] == week and not current["finished"])
        matches, updated, stale = current_matches(week) if active else (
            saved_matches(week) if week else [], None, False)
        teams = dict(Team.objects.values_list("id", "name"))
        for match in matches:
            match["home"] = teams.get(match["team_h"], "TBC")
            match["away"] = teams.get(match["team_a"], "TBC")
        matches.sort(key=lambda m: (m["kickoff_time"] is None, m["kickoff_time"], m["home"]))
        return Response(dict(gameweek=week, weeks=weeks, active=active, stale=stale,
                             updated=updated, results=matches))
