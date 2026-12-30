from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from requests import Timeout

from common.models.event import Event
from common.models.fixture import Fixture
from common.models.fixture_stats import FixtureStats
from players.models import Player
from teams.models import Team


class LiveFixtureTests(TestCase):
    url = "/api/v1/live-fixtures/"

    @classmethod
    def setUpTestData(cls):
        Event.objects.create(id=1, finished=True)
        Event.objects.create(id=2, is_current=True)
        Event.objects.create(id=3, is_next=True)
        home = Team.objects.create(id=1, name="Alpha", short_name="ALP")
        Team.objects.create(id=2, name="Beta", short_name="BET")
        player = Player.objects.create(id=5, web_name="Striker")
        past = Fixture.objects.create(id=1, event=1, team_h=1, team_a=2, finished=True,
                                      started=True, team_h_score=2, team_a_score=0)
        FixtureStats.objects.create(fixture=past, player=player, team=home, home_or_away="home",
                                    identifier="goals_scored", value=2)
        Fixture.objects.create(id=2, event=2, team_h=2, team_a=1, started=False)
        Fixture.objects.create(id=3, event=3, team_h=1, team_a=2, started=False)

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.feed = dict(id=2, event=2, team_h=2, team_a=1, started=True,
                         finished=False, finished_provisional=False, minutes=42,
                         team_h_score=0, team_a_score=1, kickoff_time="2026-09-10T18:00:00Z",
                         stats=[dict(identifier="goals_scored", h=[], a=[dict(element=5, value=1)])])

    @patch("teams.api.v1.live_fixtures.CustomSession.custom_request")
    def test_current_gameweek_and_cache(self, request):
        request.return_value.json.return_value = [dict(self.feed, id=4, kickoff_time=None, stats=[]), self.feed]
        data = self.client.get(self.url).json()
        self.assertTrue(data["active"])
        self.assertFalse(data["stale"])
        first, second = data["results"]
        self.assertEqual((first["home"], first["minutes"], first["team_a_score"]), ("Beta", 42, 1))
        self.assertEqual(first["stats"][0]["away"], [{"name": "Striker", "value": 1}])
        self.assertEqual(second["stats"], [])
        self.client.get(self.url, {"gameweek": 2})
        request.assert_called_once()
        cache.delete("live-fixtures:2")
        request.side_effect = Timeout()
        fallback = self.client.get(self.url).json()
        self.assertTrue(fallback["stale"])
        self.assertEqual(data["results"], fallback["results"])

    @patch("teams.api.v1.live_fixtures.CustomSession.custom_request", side_effect=Timeout())
    def test_unavailable_feed_returns_saved_fixtures(self, request):
        data = self.client.get(self.url).json()
        self.assertTrue(data["stale"])
        self.assertFalse(data["results"][0]["started"])

    @patch("teams.api.v1.live_fixtures.CustomSession.custom_request")
    def test_other_weeks_use_saved_data(self, request):
        data = self.client.get(self.url, {"gameweek": 1}).json()
        self.assertEqual(data["weeks"], [1, 2, 3])
        self.assertEqual(data["results"][0]["stats"][0]["home"], [{"name": "Striker", "value": 2}])
        self.assertIsNone(self.client.get(self.url, {"gameweek": 3}).json()["results"][0]["kickoff_time"])
        for invalid in ("bad", 0, 4):
            self.assertEqual(self.client.get(self.url, {"gameweek": invalid}).status_code, 400)
        request.assert_not_called()
