import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import ConsentRecord, User


@pytest.fixture
def user(db):
    return User.objects.create_user("quietfox", password="a-long-unusual-passphrase-42")


@pytest.fixture
def logged_in(client, user):
    client.force_login(user)
    return client


def test_anonymous_is_sent_to_login_from_consent_page(client, db):
    response = client.get(reverse("accounts:consent"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_user_without_consent_is_redirected_with_next(logged_in):
    response = logged_in.get(reverse("home"))
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:consent')}?next=%2F"


def test_consent_page_itself_and_crisis_page_are_not_redirected(logged_in):
    assert logged_in.get(reverse("accounts:consent")).status_code == 200
    assert logged_in.get(reverse("safety:crisis")).status_code == 200


def test_crisis_page_works_when_logged_out(client, db):
    assert client.get(reverse("safety:crisis")).status_code == 200


def test_accepting_consent_saves_record_and_unlocks_site(logged_in, user, settings):
    response = logged_in.post(reverse("accounts:consent"), {"next": "/"})
    assert response.status_code == 302
    record = ConsentRecord.objects.get(user=user)
    assert record.version == settings.CONSENT_VERSION == "v1"
    assert record.research_use is False  # optional box defaults to off
    assert logged_in.get(reverse("home")).status_code == 200


def test_research_box_is_stored(logged_in, user):
    logged_in.post(reverse("accounts:consent"), {"research_use": "on"})
    assert ConsentRecord.objects.get(user=user).research_use is True


def test_double_submit_does_not_duplicate_record(logged_in, user):
    logged_in.post(reverse("accounts:consent"))
    logged_in.post(reverse("accounts:consent"))
    assert ConsentRecord.objects.filter(user=user).count() == 1


def test_new_consent_version_asks_again(logged_in, user, settings):
    ConsentRecord.objects.create(user=user, version="v1")
    assert logged_in.get(reverse("home")).status_code == 200
    settings.CONSENT_VERSION = "v2"
    response = logged_in.get(reverse("home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:consent"))


def test_external_next_url_is_ignored(logged_in):
    response = logged_in.post(reverse("accounts:consent"), {"next": "https://evil.example/"})
    assert response.url == reverse("home")


def test_htmx_request_gets_hx_redirect_instead_of_302(logged_in):
    response = logged_in.get(reverse("home"), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert response["HX-Redirect"] == reverse("accounts:consent")


def test_delete_account_removes_user_and_consent(logged_in, user):
    ConsentRecord.objects.create(user=user, version="v1")
    assert logged_in.get(reverse("accounts:delete")).status_code == 200
    assert User.objects.filter(pk=user.pk).exists()  # GET alone deletes nothing
    response = logged_in.post(reverse("accounts:delete"))
    assert response.status_code == 302
    assert not User.objects.filter(pk=user.pk).exists()
    assert not ConsentRecord.objects.exists()
    assert "_auth_user_id" not in logged_in.session


def test_every_page_has_help_link_and_footer(logged_in, user):
    ConsentRecord.objects.create(user=user, version="v1")
    pages = [reverse("home"), reverse("safety:crisis"), reverse("accounts:consent")]
    for url in pages:
        html = logged_in.get(url).content.decode()
        assert 'href="/crisis/"' in html and "Need help now?" in html
        assert "not a substitute for professional care" in html
    anonymous = Client()
    for url in [reverse("home"), reverse("accounts:login"), reverse("accounts:register")]:
        html = anonymous.get(url).content.decode()
        assert 'href="/crisis/"' in html
