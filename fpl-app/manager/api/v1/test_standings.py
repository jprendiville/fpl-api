from unittest import TestCase
from unittest.mock import patch

from manager.api.v1 import standings


class StandingsTests(TestCase):
    def test_tied_totals_share_rank(self):
        rows = standings.ranked([dict(entry=i, total=t) for i, t in enumerate([20, 45, 45])])
        self.assertEqual([(r["entry"], r["rank"]) for r in rows], [(1, 1), (2, 1), (0, 3)])

    @patch.object(standings, "fetch")
    def test_live_total_uses_previous_week_and_deducts_hit_once(self, fetch):
        picks = [{"element": 1, "multiplier": 2}, {"element": 2, "multiplier": 0},
                 {"element": 3, "multiplier": 1}]
        fetch.side_effect = [
            {"elements": [{"id": i, "stats": {"total_points": n}}
                          for i, n in enumerate([7, 10, 4], 1)]},
            {"league": {"name": "Test"}, "standings": {"has_next": False, "results": [
                {"entry": 123, "entry_name": "Team", "player_name": "Manager", "total": 999}
            ]}},
            {"picks": picks, "entry_history": {"event_transfers_cost": 4}},
        ]
        rows, _, _, _ = standings.live_rows(1203, 18, {123: {"total": 100}})
        self.assertEqual((rows[0]["event_total"], rows[0]["total"]), (14, 114))
