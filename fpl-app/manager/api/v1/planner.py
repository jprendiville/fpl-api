"""Read-only input for a browser-local transfer plan."""
from collections import Counter, defaultdict

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from drf_spectacular.utils import extend_schema, inline_serializer
from requests import RequestException
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from common.models.event import Event
from common.models.fixture import Fixture
from fpl.properties.properties import get_properties
from manager.api.v1.standings import fetch
from manager.models import History, Pick
from players.models import Player, PlayerPrediction
from utils.custom_requests import CustomSession


def next_event():
    event = Event.objects.filter(is_next=True).first()
    if not event:
        raise NotFound("No upcoming gameweek is available.")
    return event


def squad(manager_id, week):
    config = get_properties()
    path = config.manager_base_url.format(manager_id) + config.manager_picks_url.format(week)
    try:
        with CustomSession() as session:
            data = fetch(session, path, 90)
        return week, data["picks"], data["entry_history"].get("bank"), data.get("active_chip")
    except (RequestException, PermissionDenied, ValueError, KeyError, TypeError) as exc:
        if getattr(getattr(exc, "response", None), "status_code", None) == 404:
            raise NotFound("No published squad for that manager. Check the manager ID.") from exc
        saved = Pick.objects.filter(manager_id=manager_id, gameweek__lte=week)
        latest = saved.order_by("-gameweek").values_list("gameweek", flat=True).first()
        if latest is None:
            return None
        picks = list(saved.filter(gameweek=latest).values(
            "element", "position", "is_captain", "is_vice_captain"))
        bank = History.objects.filter(manager_id=manager_id, event=latest).values_list("bank", flat=True).first()
        return latest, picks, bank, "cached"


def estimate_free_transfers(history, week):
    """Reconstruct the allowance at the start of the target transfer window."""
    rounds = sorted((row for row in history["current"] if row["event"] < week),
                    key=lambda row: row["event"])
    if not rounds or rounds[-1]["event"] != week - 1:
        return None
    protected = {chip["event"] for chip in history["chips"]
                 if chip["name"] in ("wildcard", "freehit")}
    # The first published squad is picked for free, including late entries.
    available = 1
    for previous, row in zip(rounds, rounds[1:]):
        if row["event"] != previous["event"] + 1:
            return None
        if row["event"] in protected:
            continue
        used = row["event_transfers"]
        if used < 0:
            return None
        if row["event_transfers_cost"] > 0:
            available = 1
        else:
            available = min(5, max(0, available - used) + 1)
    return available


def manager_allowance(manager_id, week):
    try:
        with CustomSession() as session:
            history = fetch(session, get_properties().event_standings_url.format(manager_id), 90)
        return estimate_free_transfers(history, week)
    except (RequestException, PermissionDenied, ValueError, KeyError, TypeError):
        return None


def fixtures_by_team(weeks):
    fixtures = defaultdict(lambda: defaultdict(list))
    for f in Fixture.objects.filter(event__in=weeks).select_related(
            "team_home", "team_away").order_by("kickoff_time", "id"):
        for team, opponent, location, difficulty in (
            (f.team_h, f.team_away, "H", f.team_h_difficulty),
            (f.team_a, f.team_home, "A", f.team_a_difficulty),
        ):
            fixtures[team][f.event].append({
                "text": f"{opponent.short_name} ({location})", "difficulty": difficulty,
            })
    return fixtures


def saved_forecasts(event):
    if not event.deadline_time:
        return {}
    year = event.deadline_time.year + int(event.deadline_time.month > 6)
    return dict(PlayerPrediction.objects.filter(
        season_id=year, gameweek_id=event.id, prediction__isnull=False,
    ).values_list("element", "prediction"))


def valid_squad(picks, positions):
    ids = {p["element"] for p in picks}
    starters = [p for p in picks if p["position"] <= 11]
    counts = Counter(positions.get(p["element"]) for p in starters)
    return (len(picks) == len(ids) == 15
            and {p["position"] for p in picks} == set(range(1, 16))
            and counts[1] == 1 and counts[2] >= 3 and counts[3] >= 2 and counts[4] >= 1
            and all(positions.get(p["element"]) == 1 for p in picks if p["position"] == 12)
            and sum(bool(p["is_captain"]) for p in starters) == 1
            and sum(bool(p["is_vice_captain"]) for p in starters) == 1
            and not any(p["is_captain"] and p["is_vice_captain"] for p in starters)
            and Counter(positions.get(i) for i in ids) == {1: 2, 2: 5, 3: 5, 4: 3})


class PlannerView(APIView):
    @extend_schema(responses=inline_serializer("TransferPlan", fields={
        "week": serializers.IntegerField(), "source_week": serializers.IntegerField(),
        "bank": serializers.IntegerField(allow_null=True), "chip": serializers.CharField(allow_null=True),
        "free_transfers": serializers.IntegerField(allow_null=True, help_text="Estimated at the last deadline."),
        "players": serializers.ListField(child=serializers.DictField()),
        "picks": serializers.ListField(child=serializers.DictField()),
        "weeks": serializers.ListField(child=serializers.IntegerField()),
        "fixtures": serializers.DictField(), "page_size": serializers.IntegerField(),
    }))
    def get(self, request, manager_id):
        event = next_event()
        current = Event.objects.filter(is_current=True, id__lt=event.id).first()
        if not current:
            raise NotFound("No published gameweek is available yet.")
        if not 0 < manager_id < 2**31:
            raise NotFound("Check the manager ID.")
        result = squad(manager_id, current.id)
        if result is None:
            return Response({"detail": "FPL could not supply this squad. Try again shortly."}, status=503)
        source, picks, bank, chip = result
        config = get_properties()
        weeks = list(Event.objects.filter(id__gte=event.id).order_by("id")
                     .values_list("id", flat=True)[:config.number_of_gameweeks])
        fixtures = fixtures_by_team(weeks)
        forecasts = saved_forecasts(event)
        players = []
        names = {}
        for p in Player.objects.select_related("player_team", "player_type", "player_status").filter(
                player_type_id__in=[1, 2, 3, 4], player_team__isnull=False, now_cost__isnull=False):
            names[p.player_team_id] = p.player_team.short_name
            players.append(dict(
                id=p.id, name=p.web_name, team=p.player_team.short_name, club=p.player_team.name,
                position=p.player_type_id, type=p.player_type.singular_name_short,
                status=p.status, colour=getattr(p.player_status, "colour", None),
                description=getattr(p.player_status, "description", None), news=p.news,
                now_cost=p.now_cost, form=p.form, total_points=p.total_points, vapm=p.vapm,
                ep_next=p.ep_next, prediction=forecasts.get(p.id) if fixtures[p.player_team_id][event.id] else 0,
            ))
        if not valid_squad(picks, {p["id"]: p["position"] for p in players}):
            return Response({"detail": "Published squad incomplete. Refresh player data and retry."}, status=409)
        return Response(dict(
            week=event.id, source_week=source, chip=chip, bank=bank, page_size=config.page_size,
            free_transfers=manager_allowance(manager_id, event.id),
            weeks=weeks, fixtures={names[t]: dict(matches) for t, matches in fixtures.items() if t in names},
            players=players, picks=sorted(picks, key=lambda p: p["position"]),
        ))


class PreviewView(APIView):
    """Share one provisional model run across managers while the current week is unfinished."""
    @extend_schema(responses=inline_serializer("PlannerPreview", fields={
        "week": serializers.IntegerField(), "points": serializers.DictField(),
    }))
    def get(self, request):
        event = next_event()
        key = f"planner:preview:{event.id}:{event.deadline_time.timestamp() if event.deadline_time else 0}"
        points = saved_forecasts(event) or cache.get(key)
        if points is None:
            if not cache.add(key + ":running", True, 180):
                return Response({"week": event.id, "pending": True}, status=202)
            try:
                from fpl.dataloader.load.load_predictions import forecast_records
                rows = forecast_records(event, completed_only=True) or []
                points = {row.element: row.prediction for row in rows}
                cache.set(key, points, 900)
            finally:
                cache.delete(key + ":running")
        return Response({"week": event.id, "points": points})
