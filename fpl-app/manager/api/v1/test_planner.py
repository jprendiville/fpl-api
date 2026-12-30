from datetime import UTC, datetime
from unittest.mock import patch

from django.test import TestCase
from requests import Timeout

from common.models.event import Event
from manager.api.v1.planner import estimate_free_transfers, valid_squad
from players.models import ElementType, Player
from teams.models import Team


class PlannerTests(TestCase):
    url = "/api/v1/transfer-planner/123/"

    @classmethod
    def setUpTestData(cls):
        Event.objects.create(id=18, is_current=True)
        Event.objects.create(id=19, is_next=True, deadline_time=datetime(2027, 1, 1, tzinfo=UTC))
        team = Team.objects.create(id=1, name="Brighton", short_name="BHA")
        roles = {i: ElementType.objects.create(id=i, singular_name_short=str(i)) for i in range(1, 5)}
        cls.positions = dict(enumerate([1, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 1, 2, 2, 3], 1))
        cls.picks = []
        for i, position in cls.positions.items():
            Player.objects.create(id=i, web_name=str(i), player_team=team, player_type=roles[position],
                                  now_cost=55, ep_next=2, status="a")
            cls.picks.append(dict(element=i, position=i, is_captain=i == 9, is_vice_captain=i == 8))

    @patch("manager.api.v1.planner.fetch")
    def test_published_squad_is_ordered_and_targets_next_week(self, fetch):
        fetch.side_effect = [
            {"picks": self.picks[::-1], "entry_history": {"bank": 9}},
            {"current": [{"event": i, "event_transfers": 0, "event_transfers_cost": 0}
                         for i in range(16, 19)], "chips": []},
        ]
        data = self.client.get(self.url).json()
        self.assertEqual(data["free_transfers"], 3)
        self.assertEqual((data["source_week"], data["week"], data["bank"]), (18, 19, 9))
        self.assertEqual(data["picks"], self.picks)
        self.assertEqual(len(data["players"]), 15)

    def test_rollover_cap_and_two_transfers_in_each_of_last_two_weeks(self):
        used = [0, 0, 0, 3, 0, 2, 1, 0, 0, 0, 0, 2, 0, 1, 0, 1, 2, 2]
        history = {"current": [{"event": i, "event_transfers": n, "event_transfers_cost": 0}
                               for i, n in enumerate(used, 1)],
                   "chips": [{"event": 9, "name": "wildcard"}]}
        self.assertEqual(estimate_free_transfers(history, 18), 4)
        self.assertEqual(estimate_free_transfers(history, 19), 3)
        self.assertIsNone(estimate_free_transfers(history, 20))

    def test_chips_hits_and_gaps(self):
        history = {"current": [{"event": i, "event_transfers": 0, "event_transfers_cost": 0}
                               for i in range(1, 6)],
                   "chips": [{"event": 3, "name": "wildcard"}, {"event": 4, "name": "freehit"}]}
        self.assertEqual(estimate_free_transfers(history, 5), 2)
        history["current"][-1].update(event_transfers=3, event_transfers_cost=4)
        self.assertEqual(estimate_free_transfers(history, 6), 1)
        history["current"].pop(2)
        self.assertIsNone(estimate_free_transfers(history, 6))

    def test_invalid_lineup(self):
        self.assertFalse(valid_squad(self.picks[:-1], self.positions))
        self.assertFalse(valid_squad(self.picks, {**self.positions, 2: 3, 15: 2}))

    @patch("manager.api.v1.planner.fetch", side_effect=Timeout)
    def test_unavailable_squad(self, fetch):
        self.assertEqual(self.client.get(self.url).status_code, 503)

    @patch("manager.api.v1.planner.cache")
    def test_concurrent_preview_does_not_start_second_model(self, cache):
        cache.get.return_value = None
        cache.add.return_value = False
        response = self.client.get("/api/v1/transfer-planner/preview/")
        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.json()["pending"])
