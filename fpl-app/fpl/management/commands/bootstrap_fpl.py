from queue import Queue

from django.core.management.base import BaseCommand, CommandError

from fpl.dataloader.load.fpl_data import load_and_save_fpl_data
from fpl.dataloader.load.load_teams import load_and_save_team_previous_position
from fpl.health import has_season
from fpl.maintenance import maintenance_lock
from players.models import Event, Fixture, LastUpdated, Player
from utils.rebuild_predictions import rebuild_predictions


class Command(BaseCommand):
    help = 'Initialise an empty FPL database or resume an interrupted installation.'

    def handle(self, **options):
        with maintenance_lock() as acquired:
            if not acquired:
                raise CommandError('Another FPL installation is running')
            self.initialise()

    def initialise(self):
        state, _ = LastUpdated.objects.get_or_create(pk=1)
        if not state.bootstrap_pending:
            if state.fpl_data and has_season():
                self.stdout.write('Existing season preserved')
                return
            if state.fpl_data or any(m.objects.exists() for m in (Event, Player, Fixture)):
                raise CommandError('Incomplete existing season. Inspect before importing.')
            state.bootstrap_pending = True
            state.save(update_fields=['bootstrap_pending'])

        if not state.fpl_data or not has_season():
            load_and_save_fpl_data(True, Queue())
            state.refresh_from_db()
            if not state.fpl_data or not has_season():
                raise CommandError('Incomplete FPL import')
        load_and_save_team_previous_position()
        count, skipped = rebuild_predictions(True, True)
        if skipped:
            raise CommandError(f'Predictions incomplete for gameweeks {skipped}')
        LastUpdated.objects.filter(pk=1).update(bootstrap_pending=False)
        self.stdout.write(f'Initialised season with {count} prediction gameweeks')
