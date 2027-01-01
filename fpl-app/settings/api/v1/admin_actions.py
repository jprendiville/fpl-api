"""Maintenance endpoints. The database coordinates runs across API workers."""
import logging
from datetime import timedelta
from queue import Queue
from threading import Thread

from django.db import IntegrityError, connections, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.parsers import JSONParser
from fpl.permissions import MaintenancePermission
from fpl.maintenance import maintenance_lock
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from fpl.dataloader.load.fpl_data import load_and_save_fpl_data, load_and_save_player_data
from fpl.dataloader.load.load_managers import manager_picks_notok
from fpl.exceptions.fpl_data_exceptions import FplDataError, FplPlayerDataError
from settings.models import AdminRun
from utils.rebuild_predictions import rebuild_predictions

logger = logging.getLogger(__name__)


class ActionRequest(serializers.Serializer):
    action = serializers.ChoiceField(choices=[
        "refresh-all", "refresh-players", "rebuild-current", "rebuild-all",
    ])


class RunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdminRun
        fields = ("id", "action", "status", "message", "details", "started", "updated")


def perform(run):
    if run.action.startswith("rebuild-"):
        def progress(week, count):
            run.message = f"Calculating GW{week} ({count} gameweeks requested)."
            run.save(update_fields=["message", "updated"])

        count, skipped = rebuild_predictions(True, run.action == "rebuild-all", progress=progress)
        if not count:
            return "failed", "No eligible gameweek. Refresh FPL data first.", []
        if skipped:
            return ("partial" if count > len(skipped) else "failed",
                    "Missing prediction data. Refresh FPL data and retry.",
                    [f"GW{week} skipped" for week in skipped])
        return "success", f"Rebuilt predictions for {count} gameweek(s).", []

    full = run.action == "refresh-all"
    loader = load_and_save_fpl_data if full else load_and_save_player_data
    failures = Queue()
    try:
        loader(True, failures)
    except FplPlayerDataError:
        teams = []
        while not failures.empty():
            team, _ = failures.get()
            teams.append(team)
        return ("partial" if teams else "failed",
                "Player refresh incomplete. Retry the refresh.", teams)
    except FplDataError:
        return "failed", "Could not retrieve FPL data. Check the feed and retry.", []
    if full and manager_picks_notok().exists():
        return "partial", "FPL data refreshed. Some manager picks reference missing players.", []
    return "success", "FPL data refreshed." if full else "Player data refreshed.", []


def execute(run):
    try:
        try:
            with maintenance_lock() as acquired:
                if acquired:
                    status, message, details = perform(run)
                else:
                    status, message, details = "failed", "A data update is in progress. Try again later.", []
        except Exception:
            logger.exception("Admin action %s failed", run.pk)
            status, message, details = "failed", "Action failed. Check the API logs before retrying.", []
        AdminRun.objects.filter(pk=run.pk, status="running").update(
            status=status, message=message, details=details, updated=timezone.now())
    finally:
        connections.close_all()


def expire_interrupted_runs():
    # Recover the slot if a server restart interrupted a worker.
    AdminRun.objects.filter(status="running", updated__lt=timezone.now() - timedelta(hours=2)).update(
        status="failed", message="Worker timed out. Check the API logs before retrying.", updated=timezone.now())


class AdminActionsView(APIView):
    permission_classes = [MaintenancePermission]
    parser_classes = [JSONParser]

    @extend_schema(responses={200: RunSerializer, 204: None})
    def get(self, request):
        """Return the latest action, or HTTP 204 before the first run."""
        run = AdminRun.objects.order_by("-pk").first()
        if not run:
            return Response(status=204)
        if run.status == "running" and run.updated < timezone.now() - timedelta(hours=2):
            run.status = "failed"
            run.message = "Worker timed out. Check the API logs before retrying."
        return Response(RunSerializer(run).data)

    @extend_schema(request=ActionRequest, responses={202: RunSerializer, 409: RunSerializer})
    def post(self, request):
        """Start a background action. A conflicting run is returned with HTTP 409."""
        payload = ActionRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        expire_interrupted_runs()
        try:
            with transaction.atomic():
                run = AdminRun.objects.create(action=payload.validated_data["action"], message="Starting...")
        except IntegrityError:
            existing = AdminRun.objects.order_by("-pk").first()
            if not existing:
                raise
            return Response(RunSerializer(existing).data, status=409)
        snapshot = RunSerializer(run).data
        try:
            Thread(target=execute, args=(run,), name=f"admin-{run.pk}").start()
        except RuntimeError:
            run.status = "failed"
            run.message = "Could not start the worker. Retry later."
            run.save()
            return Response(RunSerializer(run).data, status=503)
        return Response(snapshot, status=202)
