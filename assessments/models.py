from django.conf import settings
from django.db import models


class Assessment(models.Model):
    """One completed PHQ-9 or GAD-7 (shared data contract).

    The research app and the tracking dashboard read `user`, `kind`, `total` and
    `created_at` (see research/sources.py and tracking/integrations.py), so these
    names must not change. `answers` and `item9` are never exported by research.
    """

    KIND_CHOICES = [("PHQ9", "PHQ-9"), ("GAD7", "GAD-7")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assessments")
    kind = models.CharField(max_length=8, choices=KIND_CHOICES)
    answers = models.JSONField(default=list)
    total = models.PositiveSmallIntegerField()
    band = models.CharField(max_length=20)
    item9 = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def score(self):
        """Read-only alias for `total`."""
        return self.total

    def __str__(self):
        return f"{self.kind} {self.total} ({self.created_at:%Y-%m-%d})"
