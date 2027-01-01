from datetime import datetime, timezone
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from fpl.dataloader.load.load_players import save_player_status
from players.models import (Event, Fixture, LastUpdated, Player, PlayerHistory,
                            PlayerPrediction, PlayerStatus)
from teams.models import Team, TeamPreviousPosition


class DeploymentTests(TestCase):
    def seed(self, force, queue):
        kickoff = datetime(2026, 8, 15, tzinfo=timezone.utc)
        for i in range(1, 21):
            Team.objects.create(id=i, name=f'Team {i}')
        Event.objects.create(id=1, finished=True, deadline_time=kickoff)
        Fixture.objects.create(id=1, team_h=1, team_a=2, kickoff_time=kickoff)
        Player.objects.create(id=1, team=1, element_type=2, status='a')
        PlayerHistory.objects.create(element=1, round=1, kickoff_time=kickoff,
                                     opponent_team=2, was_home=True, total_points=8)
        LastUpdated.objects.filter(pk=1).update(fpl_data=kickoff)

    @patch('fpl.management.commands.bootstrap_fpl.load_and_save_fpl_data')
    def test_install_resume_and_upgrade(self, download):
        self.assertEqual(self.client.get('/health/live/').status_code, 200)
        self.assertEqual(self.client.get('/health/ready/').status_code, 503)
        download.side_effect = self.seed
        with patch('fpl.management.commands.bootstrap_fpl.rebuild_predictions', return_value=(1, [1])):
            with self.assertRaises(CommandError):
                call_command('bootstrap_fpl')
        self.assertEqual(self.client.get('/health/ready/').status_code, 503)
        call_command('bootstrap_fpl')
        self.assertEqual(TeamPreviousPosition.objects.count(), 20)
        prediction = PlayerPrediction.objects.get()
        self.assertEqual(prediction.prediction, 2)
        self.assertEqual(self.client.get('/health/ready/').status_code, 200)
        call_command('bootstrap_fpl')
        self.assertEqual(PlayerPrediction.objects.get().pk, prediction.pk)
        download.assert_called_once()

    def test_preserve_partial_existing_data(self):
        Event.objects.create(id=1)
        with self.assertRaises(CommandError):
            call_command('bootstrap_fpl')

    def test_preserve_status(self):
        PlayerStatus.objects.create(status='a', description='Custom')
        save_player_status([Player(status='a')])
        self.assertEqual(PlayerStatus.objects.get(status='a').description, 'Custom')

    @override_settings(PRODUCTION=True)
    def test_anonymous_maintenance_blocked(self):
        for url in ('settings/admin-actions/', 'reload-league/1203/'):
            self.assertIn(self.client.post('/api/v1/' + url).status_code, (401, 403))
