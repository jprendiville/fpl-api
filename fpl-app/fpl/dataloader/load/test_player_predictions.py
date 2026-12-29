from datetime import date, datetime, timezone
from unittest import TestCase
from unittest.mock import DEFAULT, patch

import pandas as pd

from fpl.dataloader.load import load_predictions as pp
from fpl.dataloader.load.load_predictions import get_predictions


def match(player, week, day, points):
    row = dict.fromkeys(pp.STATS, 0)
    row.update(element=player, round=week, minutes=90, total_points=points,
               defensive_contribution=points, expected_goals=0.5,
               kickoff_time=datetime(2026, 8, day, tzinfo=timezone.utc),
               was_home=True, opponent_team=2, team_h_score=2, team_a_score=1)
    return row


class PredictionTests(TestCase):
    def test_opening_week_baseline_ignores_actual_scores(self):
        rows = pd.DataFrame([match(1, 1, 1, 0), match(2, 1, 1, 15)])
        self.assertEqual(pp.predict_points(rows, None, 1).prediction.tolist(), [2, 2])

    def test_form_is_per_player_and_frozen_before_double_gameweek(self):
        rows = pd.DataFrame([match(1, 2, 10, 7), match(2, 1, 2, 100),
                             match(1, 1, 1, 4), match(1, 2, 8, 8), match(1, 3, 15, 2)])
        rows['birth_date'] = date(2000, 1, 1)
        rows['team_join_date'] = None
        rows.loc[2, 'minutes'] = 45
        features = pp.calc_stats(rows, 2)
        self.assertTrue(pd.isna(features.loc[2, 'recent_total_points']))
        self.assertEqual(features.loc[[0, 3], 'recent_defensive_contribution'].tolist(), [4, 4])
        self.assertEqual(features.loc[0, 'recent_expected_goals_per_90'], 1)
        self.assertEqual(features.loc[4, 'recent_total_points'], 7.5)
        self.assertAlmostEqual(features.loc[0, 'age'], 26.6, places=1)

    def test_rebuild_double_gameweek(self):
        with patch.multiple(pp, **{name: DEFAULT for name in (
            'PlayerHistory', 'Player', 'Fixture', 'TeamPreviousPosition',
            'Season', 'transaction', 'get_league_table_by_gameweek', 'get_properties'
        )}) as mocks, patch.object(pp.PlayerPrediction, 'objects') as saved:
            mocks['get_properties'].return_value.rolling_average = 4
            mocks['PlayerHistory'].objects.filter.return_value.values.return_value = [
                match(1, 1, 1, 4), match(1, 2, 8, 8), match(1, 2, 10, 7)]
            mocks['Player'].objects.values.return_value = [
                dict(id=1, team=1, element_type=2, birth_date=None, team_join_date=None, status='a')]
            # A zero-minute player still receives a prediction for each fixture.
            mocks['PlayerHistory'].objects.filter.return_value.values.return_value[0]['minutes'] = 0
            mocks['Fixture'].objects.filter.return_value.values.return_value = [
                dict(team_h=1, team_a=2, kickoff_time=match(1, 2, 8, 0)['kickoff_time']),
                dict(team_h=3, team_a=1, kickoff_time=match(1, 2, 10, 0)['kickoff_time'])]
            from players.models import Event
            for finished in (True, False):
                get_predictions(Event(id=2, finished=finished))
                prediction, = saved.bulk_create.call_args.args[0]
                self.assertEqual(prediction.prediction, 8)
                self.assertEqual(prediction.total_points, 15 if finished else None)
                self.assertEqual(prediction.opponent_id, 2 if finished else 3)

            mocks['PlayerHistory'].objects.filter.return_value.values.return_value = []
            saved.bulk_create.reset_mock()
            get_predictions(Event(id=1, finished=False, deadline_time=datetime(2026, 8, 1, tzinfo=timezone.utc)))
            prediction, = saved.bulk_create.call_args.args[0]
            self.assertEqual(prediction.prediction, 4)
            self.assertIsNone(prediction.total_points)
