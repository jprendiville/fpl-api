from unittest.mock import patch

from django.test import TestCase

from players.models import ElementType, Player
from teams.models import Team


class PriceChangesTests(TestCase):
    url = "/api/v1/price-changes/"

    @classmethod
    def setUpTestData(cls):
        team = Team.objects.create(id=1, name="Brighton", short_name="BHA")
        position = ElementType.objects.create(id=2, singular_name_short="DEF")
        for i, (delta, ownership) in enumerate([(1, 15), (-2, 9), (0, 40), (1, 20), (None, 5)], 1):
            Player.objects.create(id=i, web_name=f"Player {i}", player_team=team,
                                  player_type=position, now_cost=55 + i, status="a",
                                  selected_by_percent=ownership, cost_change_event=delta)

    def test_signed_changes_and_previous_price(self):
        rows = self.client.get(self.url).json()
        self.assertEqual([p["id"] for p in rows], [4, 1, 2])
        self.assertEqual([p["old_cost"] for p in rows], [58, 55, 59])
        self.assertEqual(rows[2]["cost_change_event"], -2)
        self.assertEqual((rows[0]["team"], rows[0]["position"]), ("BHA", "DEF"))

    @patch("common.api.v1.pagination.get_properties")
    def test_paginated_directions_use_configured_size(self, properties):
        properties.return_value.page_size = 1
        rises = self.client.get(self.url, {"direction": "rises", "page": 2}).json()
        self.assertEqual(rises["page_size"], 1)
        self.assertEqual(rises["count"], 2)
        self.assertEqual([p["id"] for p in rises["results"]], [1])
        falls = self.client.get(self.url, {"direction": "falls"}).json()
        self.assertEqual(falls["count"], 1)
        self.assertEqual(falls["results"][0]["id"], 2)

    def test_shared_filters(self):
        params = dict(player_team=1, player_type=2, max_cost=56)
        self.assertEqual([p["id"] for p in self.client.get(self.url, params).json()], [1])
        for key in ("player_team", "player_type"):
            self.assertEqual(self.client.get(self.url, {key: 3}).json(), [])
        self.assertEqual(self.client.get(self.url, {"max_cost": "invalid"}).status_code, 400)
