from django.db import models


class AdminRun(models.Model):
    """One running maintenance action across all API workers."""

    action = models.CharField(max_length=32)
    status = models.CharField(max_length=16, default="running")
    message = models.TextField(default="")
    details = models.JSONField(default=list)
    started = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["status"], condition=models.Q(status="running"),
                                    name="one_running_admin_action"),
        ]
