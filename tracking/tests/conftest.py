import pytest
from django.conf import settings


@pytest.fixture
def user(db, django_user_model):
    u = django_user_model.objects.create_user("sam", password="Sunny-River-4821", is_adult_confirmed=True)
    # ASSUMES ConsentRecord(user, version). Adjust here if the real fields differ.
    from accounts.models import ConsentRecord

    ConsentRecord.objects.create(user=u, version=settings.CONSENT_VERSION)
    return u


@pytest.fixture
def client_in(client, user):
    client.force_login(user)
    return client
