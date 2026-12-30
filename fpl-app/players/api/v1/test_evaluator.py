from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TestCase

from common.models.season import Season
from players.models import ElementType, Event, Player
from players.models.player_history import PlayerHistory
from players.models.player_prediction import PlayerPrediction
from teams.models import Team


class EvaluatorTests(TestCase):
    url = "/api/v1/prediction-evaluator/"

    @classmethod
    def setUpTestData(cls):
        season = Season.objects.create(season=2027)
        team = Team.objects.create(id=1, name="Brighton", short_name="BHA")
        position = ElementType.objects.create(id=2, singular_name_short="DEF")
        player = Player.objects.create(id=1, web_name="Test", player_team=team,
                                       player_type=position, now_cost=55, status="a")
        for week in (1, 2, 3):
            event = Event.objects.create(id=week, finished=week < 3)
            PlayerPrediction.objects.create(
                player=player, element=1, gameweek=event, season=season,
                prediction="3.25", total_points=week, finished=True,
            )

    @patch("players.api.v1.evaluator.get_properties")
    def test_filter_defaults_do_not_exclude_players(self, properties):
        properties.return_value.minutes_played = 45
        properties.return_value.page_size = 7
        properties.return_value.minimum_actual = 5
        data = self.client.get(self.url).json()
        self.assertEqual(data["default_minutes"], 45)
        self.assertEqual(data["page_size"], 7)
        self.assertEqual(data["default_actual"], 5)
        self.assertEqual(len(data["players"]), 1)

    def test_history_summary_uses_current_player_stats(self):
        Player.objects.update(total_points=128, form="5.20", vapm="0.35", ep_next="6.10")
        row = self.client.get(self.url).json()["players"][0]
        self.assertEqual(row["now_cost"], 55)
        self.assertEqual(row["total_points"], 128)
        self.assertEqual(row["actual"], 2)
        self.assertEqual(row["form"], 5.2)
        self.assertEqual(row["vapm"], 0.35)
        self.assertEqual(row["ep_next"], 6.1)

    def test_completed_weeks_and_missing_minutes(self):
        data = self.client.get(self.url).json()
        self.assertEqual(data["weeks"], [2, 1])
        self.assertEqual(data["gameweek"], 2)
        self.assertIsNone(data["players"][0]["minutes"])
        self.assertEqual(data["players"][0]["difference"], -1.25)
        self.assertEqual(self.client.get(self.url, {"gameweek": 3}).status_code, 400)

    def test_double_gameweek(self):
        for fixture, year in enumerate((2025, 2026, 2026), 1):
            PlayerHistory.objects.create(
                player_id=1, element=1, round=1, fixture=fixture, minutes=65,
                kickoff_time=datetime(year, 8, fixture, tzinfo=UTC), opponent_id=1,
            )
        rows = self.client.get(self.url, {"gameweek": 1}).json()["players"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["minutes"], 130)
        self.assertEqual(len(rows[0]["fixtures"]), 2)
        self.assertEqual(rows[0]["actual"], 1)

    def test_no_scored_predictions(self):
        PlayerPrediction.objects.update(total_points=None)
        self.assertEqual(self.client.get(self.url).json()["players"], [])
