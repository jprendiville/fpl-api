from unittest import TestCase
from unittest.mock import patch

from fpl.dataloader.load import load_managers as loader
from players.models import Event


class ManagerStandingsTests(TestCase):
    @patch.object(loader, 'get_or_save_manager_team')
    @patch.object(loader, 'get_manager_league_standing_id', return_value=42)
    @patch.object(loader.ClassicLeagueStandings, 'save', autospec=True)
    @patch.object(loader, 'CustomSession')
    def test_extra_fields_in_standings(self, session, save, lookup, team):
        event = Event(id=1)
        row = dict(entry=2143284, player_name=None, club_badge_src='badge.png',
                   rank=3, total=999, future_field=True)
        session.return_value.custom_request.return_value.text = (
            '{"current":[{"event":1,"points":58,"total_points":58}]}'
        )
        loader.parse_and_save_manager_standings(
            {'league': {'id': 1203}, 'standings': {'results': [row]}}, event
        )
        team.assert_called_once_with(1203, 2143284, event)
        save.assert_called_once()
        standing, = save.call_args.args
        lookup.assert_called_once_with(standing)
        self.assertEqual((standing.id, standing.league_id, standing.gameweek_id), (42, 1203, 1))
        self.assertEqual((standing.rank, standing.player_name), (3, ''))
        self.assertEqual((standing.event_total, standing.total), (58, 58))
