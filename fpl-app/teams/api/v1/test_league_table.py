from datetime import datetime, timezone
from unittest.mock import patch

import pandas as pd
from django.test import TestCase

from common.models.fixture import Fixture
from fpl.dataloader.load import load_predictions
from teams.models import Team


class LeagueTableTests(TestCase):
    url = "/api/v1/league-table/"

    @classmethod
    def setUpTestData(cls):
        for i, name in enumerate(["Alpha", "Beta", "Gamma", "Delta"], 1):
            Team.objects.create(id=i, name=name, short_name=name[:3])
        for i, (week, day, home, away, gf, ga) in enumerate([
            (1, 1, 1, 2, 1, 0),
            (1, 2, 3, 4, 3, 2),
            (2, 8, 2, 1, 4, 0),
            (8, 22, 3, 4, 1, 1),
            (9, 29, 1, 2, 5, 0),
        ], 1):
            Fixture.objects.create(
                id=i, event=week, team_h=home, team_a=away, team_h_score=gf, team_a_score=ga,
                finished=week != 9, kickoff_time=datetime(2026, 8, day, 23, 30, tzinfo=timezone.utc),
            )

    def table(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_gameweek_cutoff_and_goals_scored(self):
        first = self.table(gameweek=1)
        self.assertEqual([r["name"] for r in first], ["Gamma", "Alpha", "Delta", "Beta"])
        self.assertEqual(self.table(gameweek=2)[0]["name"], "Beta")
        self.assertEqual(self.table(gameweek=7), self.table(gameweek=2))
        self.assertEqual(self.table(gameweek=8)[0]["total_points"], 4)
        self.assertEqual(self.table(), self.table(gameweek=8))

    def test_date_includes_whole_day(self):
        self.assertEqual(self.table(event_date="2026-07-31"), [])
        self.assertEqual(len(self.table(event_date="2026-08-01")), 2)
        self.assertEqual(self.table(event_date="2026-08-02"), self.table(gameweek=1))

    def test_invalid_cutoffs(self):
        for params in ({"gameweek": "bad"}, {"gameweek": 0}, {"event_date": "2026-02-31"}):
            self.assertEqual(self.client.get(self.url, params).status_code, 400)

    def test_forecast_uses_only_previous_rounds(self):
        rows = pd.DataFrame(dict(round=[1, 2, 3], team=1, opponent_team=2, was_home=1))
        with patch.object(load_predictions, "calc_stats", return_value=pd.DataFrame(index=rows.index)):
            features = load_predictions.build_features(rows, 2027, 4)
        self.assertTrue(pd.isna(features.loc[0, "team_rank"]))
        self.assertEqual(features.team_rank.iloc[1:].tolist(), [2, 3])
        self.assertEqual(features.opponent_rank.iloc[1:].tolist(), [4, 1])
