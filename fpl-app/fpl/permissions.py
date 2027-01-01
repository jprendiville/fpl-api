from django.conf import settings
from rest_framework.permissions import BasePermission, SAFE_METHODS


class MaintenancePermission(BasePermission):
    """Keep local development convenient. Require staff for deployed mutations."""

    def has_permission(self, request, view):
        return (request.method in SAFE_METHODS or not settings.PRODUCTION
                or bool(request.user and request.user.is_staff))
