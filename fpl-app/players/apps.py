""" This module is the application config for Players """

import logging
import os
import sys

from django.apps import AppConfig

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class PlayersConfig(AppConfig):
    """ Class model for Players """

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'players'

    def ready(self):
        """ Updating the data """
        if ('runserver' in sys.argv and os.getenv('FPL_ENV') != 'production'
                and (os.getenv('RUN_MAIN') == 'true' or '--noreload' in sys.argv)):
            from fpl.startup import startup
            from fpl.dataloader import scheduled_updater
            startup()
            scheduled_updater.start()
