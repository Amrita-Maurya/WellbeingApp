"""A3: data download, account deletion leaves nothing, and no user can read another's data."""
import json
import re

import pytest
from django.apps import apps
from django.test import Client, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from accounts.export import user_owned_relations
from accounts.models import ConsentRecord, User
from tracking.models import CheckIn

PASSWORD = "a-long-unusual-passphrase-42"
A_NOTE = "ALICE-PRIVATE-NOTE-7731"
B_NOTE = "BOB-PRIVATE-NOTE-4482"


def make_user(name, note):
    user = User.objects.create_user(name, password=PASSWORD, is_adult_confirmed=True)
    ConsentRecord.objects.create(user=user, version="v1", research_use=True)
    CheckIn.objects.create(user=user, mood=4, energy=3, stress=2, sleep_hours=7, note=note)
    return user


@pytest.fixture
def alice(db):
    return make_user("alice", A_NOTE)


@pytest.fixture
def bob(db):
    return make_user("bob", B_NOTE)


def client_for(user):
    c = Client()
    c.force_login(user)
    return c


# --- 1. download ------------------------------------------------------------
def test_download_has_own_data_only(alice, bob):
    resp = client_for(bob).get(reverse("accounts:download"))
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/json"
    assert resp["Content-Disposition"].startswith("attachment;")
    assert resp["Cache-Control"] == "no-store"
    body = resp.content.decode()
    data = json.loads(body)
    assert data["account"]["username"] == "bob"
    assert B_NOTE in body
    assert A_NOTE not in body and "alice" not in body
    assert [c["note"] for c in data["tracking.checkin"]] == [B_NOTE]
    assert [c["version"] for c in data["accounts.consentrecord"]] == ["v1"]
    assert "password" not in body


def test_download_has_every_owned_model_key(alice):
    data = json.loads(client_for(alice).get(reverse("accounts:download")).content)
    for rel in user_owned_relations():
        m = rel.related_model._meta
        assert f"{m.app_label}.{m.model_name}" in data


def test_download_ignores_user_id_params(alice, bob):
    resp = client_for(bob).get(reverse("accounts:download"), {"user": alice.pk, "user_id": alice.pk})
    assert A_NOTE not in resp.content.decode()


def test_download_requires_login(alice):
    resp = Client().get(reverse("accounts:download"))
    assert resp.status_code == 302 and "/login/" in resp.url


def test_download_and_privacy_work_without_consent(db):
    user = User.objects.create_user("new", password=PASSWORD)  # no ConsentRecord
    c = client_for(user)
    assert c.get(reverse("accounts:download")).status_code == 200
    assert c.get(reverse("accounts:data")).status_code == 200
    assert c.get(reverse("accounts:privacy")).status_code == 200


def test_privacy_page_is_public_and_covers_the_promises(db):
    html = Client().get(reverse("accounts:privacy")).content.decode()
    for phrase in ["no ads", "never sell", "Delete my account", "de-identified", "Download"]:
        assert phrase.lower() in html.lower()


def test_no_third_party_scripts_on_pages(alice):
    c = client_for(alice)
    for url in [reverse("home"), reverse("accounts:privacy"), reverse("tracking:dashboard")]:
        html = c.get(url).content.decode()
        assert not re.search(r'<(script|link)[^>]+(src|href)="https?://', html), url


# --- 2. deletion leaves nothing ----------------------------------------------
def test_delete_account_leaves_nothing_behind(alice, bob):
    pk = alice.pk
    c = client_for(alice)
    assert c.get(reverse("accounts:delete")).status_code == 200
    assert User.objects.filter(pk=pk).exists()  # confirm page alone deletes nothing
    assert c.post(reverse("accounts:delete")).status_code == 302

    assert not User.objects.filter(pk=pk).exists()
    assert "_auth_user_id" not in c.session
    for rel in user_owned_relations():  # every model that points at a user
        assert not rel.related_model.objects.filter(**{rel.field.attname: pk}).exists(), rel
    assert not CheckIn.objects.filter(note=A_NOTE).exists()
    assert not Client().login(username="alice", password=PASSWORD)
    # Bob is untouched
    assert User.objects.filter(pk=bob.pk).exists()
    assert CheckIn.objects.filter(user=bob).count() == 1
    assert ConsentRecord.objects.filter(user=bob).count() == 1


def test_delete_needs_post_and_login(alice):
    assert Client().post(reverse("accounts:delete")).status_code == 302
    assert User.objects.filter(pk=alice.pk).exists()


def test_delete_ignores_other_user_id_in_post(alice, bob):
    client_for(bob).post(reverse("accounts:delete"), {"user_id": alice.pk, "pk": alice.pk})
    assert User.objects.filter(pk=alice.pk).exists()
    assert not User.objects.filter(pk=bob.pk).exists()


# --- 3. no user can read another user's data by guessing ids ------------------
def _routes(patterns, prefix=""):
    for p in patterns:
        route = prefix + str(p.pattern)
        if isinstance(p, URLResolver):
            yield from _routes(p.url_patterns, route)
        elif isinstance(p, URLPattern):
            yield route


PARAM = re.compile(r"<(?:(\w+):)?(\w+)>")
SKIP_PREFIXES = ("admin/", "static/")


def id_routes():
    for route in _routes(get_resolver().url_patterns):
        if route.startswith(SKIP_PREFIXES) or "(?P" in route:
            continue
        params = PARAM.findall(route)
        if params and all(conv == "int" for conv, _ in params):
            yield route


def owned_pks(user):
    """Primary keys of every row the user owns, in any model, plus the user's own id."""
    pks = {user.pk}
    for rel in user_owned_relations():
        pks.update(rel.related_model.objects.filter(**{rel.field.name: user}).values_list("pk", flat=True))
    return sorted(pks)


def guess_leaks(victim, attacker, markers):
    """Return (url, status) pairs where `attacker` got a 200 or saw the victim's text."""
    c = client_for(attacker)
    leaks = []
    for route in id_routes():
        for pk in owned_pks(victim):
            url = "/" + PARAM.sub(str(pk), route)
            resp = c.get(url)
            body = resp.content.decode(errors="ignore")
            if resp.status_code == 200 or any(m in body for m in markers):
                leaks.append((url, resp.status_code))
    return leaks


def test_guessing_ids_never_shows_another_users_data(alice, bob):
    """Walks every URL with an <int:...> id in the real project. Fails on any 200 or leaked text."""
    assert guess_leaks(alice, bob, [A_NOTE]) == []


@override_settings(ROOT_URLCONF="accounts.tests.leaky_urls")  # Django resets the URL caches itself
def test_guard_catches_a_leaky_view_and_passes_a_safe_one(alice, bob):
    leaks = guess_leaks(alice, bob, [A_NOTE])
    assert any(u.startswith("/leaky/") for u, _ in leaks)
    assert not any(u.startswith("/safe/") for u, _ in leaks)


def test_tracking_pages_show_only_own_data(alice, bob):
    c = client_for(bob)
    page = c.get(reverse("tracking:check_in"))
    assert A_NOTE not in page.content.decode()
    assert page.context["form"].initial["note"] == B_NOTE  # Bob's own entry, not Alice's
    dash = c.get(reverse("tracking:dashboard"))
    assert A_NOTE not in dash.content.decode()


def test_assessments_are_scoped_to_the_user_if_the_model_exists(alice, bob):
    try:
        apps.get_model("assessments", "Assessment")
    except LookupError:
        pytest.skip("assessments.Assessment not merged yet; the URL-guessing test covers it once it is")
    from tracking.integrations import latest_assessments

    assert latest_assessments(bob) == {}
