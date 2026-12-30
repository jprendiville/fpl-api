""" Test suite for urls """

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from unittest.mock import patch

from players.api.v1.views import DefenceViewSet, PlayerViewSet


class TestUrls(SimpleTestCase):
    """ Test suite for urls """

    def test_admin_and_api_docs_render_without_legacy_templates(self):
        for name in ("admin:login", "swagger-ui"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_retired_html_pages_are_unavailable(self):
        for path in ("/players/prediction-evaluator", "/access-denied/", "/500/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    @patch("manager.api.v1.views.load_manager")
    @patch("manager.api.v1.views.properties")
    def test_manager_defaults_only_return_configured_ids(self, properties, load):
        properties.manager_ids = " 123, 456,123, ,invalid"
        response = self.client.get("/api/v1/managers/defaults/")
        self.assertEqual(response.json(), {"manager_ids": ["123", "456"]})
        properties.manager_ids = ""
        self.assertEqual(self.client.get("/api/v1/managers/defaults/").json(), {"manager_ids": []})
        load.assert_not_called()

    def test_players_list_url(self):
        """players list endpoint is routed and named correctly"""
        url = reverse('v1:players-list')
        match = resolve(url)
        self.assertEqual(match.view_name, 'v1:players-list')
        # DRF viewsets resolve to a function wrapper; .cls gives the viewset class
        self.assertTrue(issubclass(match.func.cls, PlayerViewSet))

    def test_players_detail_url(self):
        """players detail endpoint is routed and named correctly"""
        url = reverse('v1:players-detail', kwargs={'pk': 123})
        match = resolve(url)
        self.assertEqual(match.view_name, 'v1:players-detail')
        self.assertTrue(issubclass(match.func.cls, PlayerViewSet))

    def test_defence_list_url(self):
        """defence  list endpoint is routed and named correctly"""
        url = reverse('v1:defence-list')
        match = resolve(url)
        self.assertEqual(match.view_name, 'v1:defence-list')
        # DRF viewsets resolve to a function wrapper; .cls gives the viewset class
        self.assertTrue(issubclass(match.func.cls, DefenceViewSet))

    def test_defence_detail_url(self):
        """defence detail endpoint is routed and named correctly"""
        url = reverse('v1:defence-detail', kwargs={'pk': 123})
        match = resolve(url)
        self.assertEqual(match.view_name, 'v1:defence-detail')
        self.assertTrue(issubclass(match.func.cls, DefenceViewSet))
