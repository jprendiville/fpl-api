from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from settings.api.v1 import admin_actions as actions
from settings.models import AdminRun
from common.models.event import Event
from utils.rebuild_predictions import rebuild_predictions


class AdminActionTests(TestCase):
    url = "/api/v1/settings/admin-actions/"

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def post(self, action):
        return self.client.post(self.url, {"action": action}, format="json")

    def test_plain_form_cannot_start_a_run(self):
        self.assertEqual(self.client.post(self.url, {"action": "refresh-all"}).status_code, 415)
        self.assertFalse(AdminRun.objects.exists())

    @patch.object(actions, "Thread")
    def test_anonymous_access_validation_and_conflict(self, worker):
        self.assertEqual(self.client.get(self.url).status_code, 204)
        self.assertEqual(self.post("other").status_code, 400)
        self.assertEqual(self.post("refresh-all").status_code, 202)
        self.assertEqual(self.post("rebuild-all").status_code, 409)
        worker.return_value.start.assert_called_once()

    @patch("utils.rebuild_predictions.get_predictions", return_value=15)
    def test_gameweek_selection(self, predict):
        Event.objects.create(id=1, finished=True)
        current = Event.objects.create(id=2, is_current=True)
        Event.objects.create(id=3, is_next=True)
        self.assertEqual(rebuild_predictions(True), (1, []))
        predict.assert_called_once_with(current)
        predict.reset_mock()
        self.assertEqual(rebuild_predictions(True, True), (2, []))
        self.assertEqual([call.args[0].id for call in predict.call_args_list], [1, 2])

    def run_action(self, action):
        # Run the worker inline using the test transaction.
        with patch.object(actions, "Thread") as thread, patch.object(actions.connections, "close_all"):
            self.assertEqual(self.post(action).status_code, 202)
            actions.execute(*thread.call_args.kwargs["args"])
        return self.client.get(self.url).data

    @patch.object(actions, "manager_picks_notok")
    @patch.object(actions, "load_and_save_fpl_data")
    @patch.object(actions, "load_and_save_player_data")
    def test_refresh(self, players, full, picks):
        picks.return_value.exists.return_value = False
        self.assertEqual(self.run_action("refresh-all")["status"], "success")
        self.assertEqual(self.run_action("refresh-players")["status"], "success")
        for fn in (players, full):
            fn.assert_called_once()
            self.assertTrue(fn.call_args.args[0])

        def partial(force, queue):
            queue.put(("Arsenal", Exception()))
            raise actions.FplPlayerDataError

        players.side_effect = partial
        result = self.run_action("refresh-players")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["details"], ["Arsenal"])
        full.side_effect = actions.FplDataError
        self.assertEqual(self.run_action("refresh-all")["status"], "failed")

    @patch.object(actions, "rebuild_predictions")
    def test_predictions(self, rebuild):
        rebuild.return_value = (1, [])
        self.assertEqual(self.run_action("rebuild-current")["status"], "success")
        self.assertEqual(rebuild.call_args.args, (True, False))
        rebuild.return_value = (17, [2])
        result = self.run_action("rebuild-all")
        self.assertEqual(rebuild.call_args.args, (True, True))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["details"], ["GW2 skipped"])
        rebuild.side_effect = RuntimeError("internal information")
        result = self.run_action("rebuild-all")
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("internal information", result["message"])
