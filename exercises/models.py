"""Models for the exercises app.

ExerciseSession follows the shared data contract exactly. Nothing a user types
is ever stored in ``payload``: views build it from a fixed list of numbers and
yes/no flags.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

_SCALE_1_TO_5 = [MinValueValidator(1), MaxValueValidator(5)]


class ExerciseSession(models.Model):
    """One completed (or stopped-early) use of an exercise by a user."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    exercise_slug = models.CharField(max_length=64)
    mood_before = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCALE_1_TO_5)
    mood_after = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCALE_1_TO_5)
    helpful = models.PositiveSmallIntegerField(null=True, blank=True, validators=_SCALE_1_TO_5)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.exercise_slug} ({self.created_at:%Y-%m-%d})"
