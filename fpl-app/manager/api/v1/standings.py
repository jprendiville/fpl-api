from collections import defaultdict

from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from requests import RequestException
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from common.models.event import Event
from common.utils import get_active_gameweek
from fpl.properties.properties import get_properties
from manager.models import ClassicLeague, ClassicLeagueStandings, History, Pick
from players.models import Player, PlayerHistory, PlayerPrediction
from utils.custom_requests import CustomSession


def ranked(rows):
    # Rebuilds copy the current FPL rank into historical weeks. Rank by that week's total.
    rows.sort(key=lambda row: (-row["total"], row["entry"]))
    for index, row in enumerate(rows):
        row["rank"] = (rows[index - 1]["rank"] if index and rows[index - 1]["total"] == row["total"]
                       else index + 1)
    return rows


def live_score(picks, points, cost):
    return sum(points[p["element"]] * p["multiplier"] for p in picks if p["multiplier"]) - cost


def fetch(session, path, ttl, **params):
    key = f"standings:{path}:{params.get('page_standings', 1)}"
    data = cache.get(key)
    if data is None:
        response = session.custom_request("GET", get_properties().base_url + path,
                                          params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        cache.set(key, data, ttl)
    return data


def live_rows(league_id, week, previous):
    config = get_properties()
    rows, squads = [], {}
    with CustomSession() as session:
        scores = fetch(session, config.live_standings_url.format(week).rstrip("/") + "/", 45)
        points = {p["id"]: p["stats"]["total_points"] for p in scores["elements"]}
        page = 1
        while True:
            params = {"page_standings": page} if page > 1 else {}
            data = fetch(session, config.classic_league_url.format(league_id), 120, **params)
            for member in data["standings"]["results"]:
                entry = member["entry"]
                path = config.manager_base_url.format(entry) + config.manager_picks_url.format(week)
                payload = fetch(session, path, 90)
                picks = payload["picks"]
                cost = payload["entry_history"]["event_transfers_cost"]
                net = live_score(picks, points, cost)
                # Use the last final total so provisional points aren't counted twice.
                prior = previous.get(entry)
                if prior is None and week > 1:
                    history = fetch(session, config.event_standings_url.format(entry), 60)
                    prior = next((h for h in history["current"] if h["event"] == week - 1), None)
                    start = prior["total_points"] if prior else 0
                else:
                    start = prior["total"] if prior else 0
                squads[entry] = picks
                rows.append(dict(entry=entry, player_name=member["player_name"],
                                 entry_name=member["entry_name"], cost=cost,
                                 event_total=net, total=start + net))
            if not data["standings"]["has_next"]:
                break
            page += 1
    return rows, squads, points, data["league"]["name"]


def saved_rows(league_id, week):
    return list(ClassicLeagueStandings.objects.filter(
        league_id=league_id, gameweek_id=week
    ).values("entry", "player_name", "entry_name", "event_total", "total"))


class LeagueStandingsView(APIView):
    live = False

    @extend_schema(
        parameters=[OpenApiParameter("gameweek", int, description="Classic standings only.")],
        responses=inline_serializer("LeagueStandingsResult", fields={
            "league_id": serializers.IntegerField(),
            "name": serializers.CharField(allow_null=True),
            "gameweek": serializers.IntegerField(allow_null=True),
            "weeks": serializers.ListField(child=serializers.IntegerField()),
            "results": serializers.ListField(child=serializers.DictField()),
        }),
    )
    def get(self, request, league_id):
        weeks = list(Event.objects.filter(finished=True).order_by("-id").values_list("id", flat=True))
        name = ClassicLeague.objects.filter(league_id=league_id).values_list("name", flat=True).first()
        if self.live:
            active = get_active_gameweek()
            week = active.id if active else None
        else:
            week = weeks[0] if weeks else None
            if "gameweek" in request.query_params:
                value = request.query_params["gameweek"]
                if value not in map(str, weeks):
                    return Response({"detail": "Choose a completed gameweek."}, status=400)
                week = int(value)
        result = dict(league_id=league_id, name=name, gameweek=week, weeks=weeks, results=[])
        if week is None:
            return Response(result)

        previous = {r["entry"]: r for r in ranked(saved_rows(league_id, week - 1))}
        if self.live:
            try:
                rows, squads, points, result["name"] = live_rows(league_id, week, previous)
            except (RequestException, PermissionDenied, KeyError, ValueError, TypeError):
                return Response({"detail": "Live FPL scores or picks are unavailable. Try again shortly."},
                                status=502)
        else:
            rows = saved_rows(league_id, week)
            entries = [r["entry"] for r in rows]
            squads = defaultdict(list)
            for pick in Pick.objects.filter(gameweek=week, manager_id__in=entries).order_by(
                    "position").values("manager_id", "element", "multiplier", "is_captain"):
                squads[pick["manager_id"]].append(pick)
            costs = dict(History.objects.filter(event=week, manager_id__in=entries)
                         .values_list("manager_id", "event_transfers_cost"))
            for row in rows:
                row["cost"] = costs.get(row["entry"])
            points = defaultdict(int)
            for element, score in PlayerHistory.objects.filter(round=week).values_list("element", "total_points"):
                points[element] += score or 0

        names = dict(Player.objects.values_list("id", "web_name"))
        forecasts = dict(PlayerPrediction.latest_season().filter(gameweek_id=week)
                         .values_list("element", "prediction"))
        for row in ranked(rows):
            entry = row["entry"]
            row["previous_rank"] = previous.get(entry, {}).get("rank")
            picks = squads.get(entry, [])
            row["squad"] = [dict(name=names.get(p["element"], str(p["element"])),
                                 points=points.get(p["element"]), multiplier=p["multiplier"],
                                 captain=p["is_captain"]) for p in picks]
            starters = [p for p in picks if p["multiplier"]]
            row["expected"] = None
            if starters and all(forecasts.get(p["element"]) is not None for p in starters):
                cost = (row["cost"] or 0) if self.live else 0
                row["expected"] = round(float(live_score(starters, forecasts, cost)), 2)
        result["results"] = rows
        return Response(result)
