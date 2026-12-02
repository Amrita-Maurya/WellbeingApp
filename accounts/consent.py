from django.conf import settings

from .models import ConsentRecord


def has_current_consent(user):
    """True if the user accepted the consent text for settings.CONSENT_VERSION."""
    return ConsentRecord.objects.filter(user=user, version=settings.CONSENT_VERSION).exists()
