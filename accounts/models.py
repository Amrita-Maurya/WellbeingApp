from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Pseudonymous user. Email is optional; a real name is never required."""

    is_adult_confirmed = models.BooleanField(
        default=False,
        help_text="User ticked 'I am 18 or older' at registration.",
    )


class ConsentRecord(models.Model):
    """One row per user per consent version they accepted."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="consent_records",
    )
    version = models.CharField(max_length=20)
    research_use = models.BooleanField(
        default=False,
        help_text="Optional: allow anonymised use of this user's data for research.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} accepted {self.version}"
