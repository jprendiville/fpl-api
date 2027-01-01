from django.db import DatabaseError
from django.http import JsonResponse

from players.models import Event, Fixture, LastUpdated, Player


def live(request):
    return JsonResponse({'status': 'live'})


def has_season():
    return Event.objects.exists() and Player.objects.exists() and Fixture.objects.exists()


def ready(request):
    try:
        if LastUpdated.objects.filter(pk=1, bootstrap_pending=False, fpl_data__isnull=False).exists() and has_season():
            return JsonResponse({'status': 'ready'})
    except DatabaseError:
        pass
    return JsonResponse({'status': 'unavailable'}, status=503)
