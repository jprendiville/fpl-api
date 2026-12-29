""" Utilities to rebuild things """
import logging
import datetime

from django.db.models import Q
from django.utils import timezone

from fpl.dataloader.load.load_predictions import get_predictions
from fpl.enums.common_enums import DataTypeIdentifier
from fpl.properties.properties import check_update_required, get_properties
from players.models import Event, LastUpdated

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

properties = get_properties()


def rebuild_predictions(force_refresh=False, recalculate_all=False, progress=None):
    if force_refresh or check_update_required(properties.reload_full_cache_time, DataTypeIdentifier.PREDICTION):

        logger.info("Starting rebuild at %s", datetime.datetime.now())
        if recalculate_all:
            gameweeks = Event.objects.filter(Q(finished=True) | Q(is_current=True)).order_by('id')
        else:
            gameweeks = Event.objects.filter(is_current=True).order_by('id')[:1]
        gameweeks = list(gameweeks)
        skipped = []
        for gameweek in gameweeks:
            if progress:
                progress(gameweek.id, len(gameweeks))
            if not get_predictions(gameweek):
                skipped.append(gameweek.id)
        if gameweeks and not skipped:
            LastUpdated.objects.update_or_create(id=1, defaults={"prediction_data": timezone.now()})
        logger.info("Finished rebuild at %s", datetime.datetime.now())
        return len(gameweeks), skipped
    else:
        logger.info('Dont need to rebuild predictions')
