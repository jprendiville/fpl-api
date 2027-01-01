from apscheduler.schedulers.blocking import BlockingScheduler
from django.core.management.base import BaseCommand
from django.db import connections
from django.utils import timezone

from fpl.dataloader.load_data import load
from fpl.maintenance import maintenance_lock
from fpl.properties.properties import get_properties
from players.models import LastUpdated


def refresh():
    # A second scheduler must not run a concurrent refresh.
    try:
        with maintenance_lock() as acquired:
            if acquired and LastUpdated.objects.filter(pk=1, bootstrap_pending=False).exists():
                load()
    finally:
        connections.close_all()


class Command(BaseCommand):
    help = 'Run the periodic data refresh outside Gunicorn.'

    def handle(self, **options):
        scheduler = BlockingScheduler(timezone='UTC')
        scheduler.add_job(refresh, 'interval', minutes=get_properties().reload_full_cache_time,
                          next_run_time=timezone.now(), max_instances=1, coalesce=True)
        scheduler.start()
