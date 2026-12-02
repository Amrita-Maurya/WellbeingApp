from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

TAG_CHOICES = [
    ("exam", "Exam"),
    ("family", "Family"),
    ("lonely", "Lonely"),
    ("sleep", "Sleep"),
    ("work", "Work"),
    ("health", "Health"),
    ("other", "Other"),
]
TAG_VALUES = [value for value, _ in TAG_CHOICES]

_scale = [MinValueValidator(1), MaxValueValidator(5)]


class CheckIn(models.Model):
    # CASCADE: account deletion relies on it.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checkins"
    )
    date = models.DateField(default=timezone.localdate)
    mood = models.PositiveSmallIntegerField(validators=_scale)
    energy = models.PositiveSmallIntegerField(validators=_scale)
    stress = models.PositiveSmallIntegerField(validators=_scale)
    sleep_hours = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
    )
    tags = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"], name="one_checkin_per_user_per_day"
            )
        ]

    def __str__(self):
        return f"{self.user_id} {self.date}"
