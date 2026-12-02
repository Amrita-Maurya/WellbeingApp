import pytest
from django.urls import reverse

from accounts.models import User

VALID = {
    "username": "quietfox",
    "password1": "a-long-unusual-passphrase-42",
    "password2": "a-long-unusual-passphrase-42",
}


@pytest.mark.django_db
def test_register_rejected_without_adult_box(client):
    response = client.post(reverse("accounts:register"), VALID)
    assert response.status_code == 200
    assert "You need to confirm you are 18 or older" in response.content.decode()
    assert not User.objects.exists()


@pytest.mark.django_db
def test_register_with_adult_box_creates_confirmed_user_and_logs_in(client):
    response = client.post(reverse("accounts:register"), {**VALID, "is_adult": "on"})
    assert response.status_code == 302
    assert response.url == reverse("accounts:consent")
    user = User.objects.get(username="quietfox")
    assert user.is_adult_confirmed is True
    assert user.email == ""  # email is optional
    assert client.session["_auth_user_id"] == str(user.pk)


@pytest.mark.django_db
def test_register_rejects_mismatched_passwords(client):
    data = {**VALID, "password2": "something-else-entirely-77", "is_adult": "on"}
    client.post(reverse("accounts:register"), data)
    assert not User.objects.exists()


@pytest.mark.django_db
def test_login_and_logout(client):
    User.objects.create_user("quietfox", password=VALID["password1"])
    response = client.post(
        reverse("accounts:login"), {"username": "quietfox", "password": VALID["password1"]}
    )
    assert response.status_code == 302
    assert "_auth_user_id" in client.session
    client.post(reverse("accounts:logout"))
    assert "_auth_user_id" not in client.session
