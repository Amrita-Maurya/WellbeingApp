from django.conf import settings
from django.db import models


class SafetyEvent(models.Model):
    """A record that the crisis flow was shown.

    Stores ONLY who (if logged in), what kind of trigger, and when.
    It must NEVER store the text the user typed.
    """

    TRIGGER_CHOICES = [
        ("item9", "PHQ-9 item 9"),
        ("keyword", "Keyword in free text"),
        ("button", "Need help now button"),
    ]

    # Nullable so the "Need help now?" button can be logged for logged-out
    # visitors later (Task B2). CASCADE keeps Person A's account deletion
    # guarantee: deleting a user deletes their events.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="safety_events",
    )
    trigger_type = models.CharField(max_length=20, choices=TRIGGER_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.trigger_type} @ {self.created_at:%Y-%m-%d %H:%M}"
