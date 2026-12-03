import secrets

from django.conf import settings
from django.db import models


def new_pseudonym():
    return secrets.token_hex(16)


class ResearchSubject(models.Model):
    """Random, stable code used instead of the user in research exports.

    The code is random (not derived from the user id or any secret), so it cannot be
    reversed. The link to the user lives only in this row and is deleted with the user
    (CASCADE), so files exported earlier can no longer be linked to anyone afterwards.
    Also marks simulated demo users (is_demo) so they are never mistaken for real people.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="research_subject"
    )
    pseudonym = models.CharField(max_length=32, unique=True, default=new_pseudonym, editable=False)
    is_demo = models.BooleanField(default=False, help_text="Simulated demo user, not a real participant.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"subject {self.pk}"
