from unittest import TestCase
from unittest.mock import patch

from fpl.dataloader.load import load_managers
from manager.models import History, ManagerTeam


class ManagerHistoryTests(TestCase):
    @patch.object(load_managers, 'get_manager_history_id', return_value=42)
    @patch.object(History, 'save', autospec=True)
    def test_extra_entry_fields_preserve_existing_history(self, save, lookup):
        manager = ManagerTeam(id=2143284)
        entry = dict(event=17, points=61, overall_rank=12345,
                     overall_rank_percentage=2.5, future_field=True)
        load_managers.parse_and_save_history(manager, {'entry_history': entry})

        save.assert_called_once()
        history, = save.call_args.args
        lookup.assert_called_once_with(history)
        self.assertEqual((history.id, history.manager_id, history.event), (42, manager.id, 17))
        self.assertEqual((history.points, history.overall_rank), (61, 12345))
