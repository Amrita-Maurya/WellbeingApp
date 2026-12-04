import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from accounts.models import ConsentRecord
from assessments.models import Assessment
from safety.models import SafetyEvent


def _login(client, username):
    user = get_user_model().objects.create_user(username, password="pw-12345-x", is_adult_confirmed=True)
    ConsentRecord.objects.create(user=user, version=settings.CONSENT_VERSION, research_use=False)
    client.force_login(user)
    return user


def _post(client, slug, answers):
    return client.post(f"/assessments/{slug}/", {f"q{i + 1}": v for i, v in enumerate(answers)})


@pytest.mark.django_db
def test_login_required(client):
    assert client.get("/assessments/").status_code == 302


@pytest.mark.django_db
def test_index_and_forms_load(client):
    _login(client, "a")
    for url in ("/assessments/", "/assessments/phq9/", "/assessments/gad7/"):
        assert client.get(url).status_code == 200, url


@pytest.mark.django_db
def test_phq9_item9_zero_shows_result(client):
    user = _login(client, "a")
    resp = _post(client, "phq9", [1] * 8 + [0])
    a = Assessment.objects.get(user=user)
    assert (a.kind, a.total, a.score, a.item9, a.band) == ("PHQ9", 8, 8, 0, "mild")
    assert resp.status_code == 302 and resp.url == f"/assessments/result/{a.pk}/"
    assert SafetyEvent.objects.count() == 0
    assert client.get(resp.url).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("v", [1, 2, 3])
def test_phq9_item9_triggers_crisis_before_score(client, v):
    user = _login(client, "a")
    resp = _post(client, "phq9", [0] * 8 + [v])
    assert resp.status_code == 302 and resp.url.endswith("/crisis/")
    assert Assessment.objects.filter(user=user, item9=v).count() == 1       # still saved
    ev = SafetyEvent.objects.get()
    assert ev.trigger_type == "item9" and ev.user == user
    page = client.get(resp.url)                                            # no score on the crisis page
    assert page.status_code == 200 and "add up to" not in page.content.decode()
    assert SafetyEvent.objects.count() == 1                                # no duplicate "button" event


@pytest.mark.django_db
def test_gad7_never_triggers_crisis(client):
    _login(client, "a")
    resp = _post(client, "gad7", [3] * 7)
    assert not resp.url.endswith("/crisis/") and SafetyEvent.objects.count() == 0


@pytest.mark.django_db
def test_incomplete_answers_not_saved_and_answers_kept(client):
    _login(client, "a")
    resp = _post(client, "phq9", [1] * 8)       # item 9 missing
    assert resp.status_code == 200 and Assessment.objects.count() == 0
    assert "Please answer every question" in resp.content.decode()


@pytest.mark.django_db
def test_unknown_questionnaire_404(client):
    _login(client, "a")
    assert client.get("/assessments/nope/").status_code == 404


@pytest.mark.django_db
def test_other_users_result_is_404(client):
    owner = _login(client, "owner")
    a = Assessment.objects.create(user=owner, kind="GAD7", answers=[1] * 7, total=7, band="mild")
    _login(client, "intruder")
    assert client.get(f"/assessments/result/{a.pk}/").status_code == 404


@pytest.mark.django_db
def test_severe_result_suggests_support_with_gentle_wording(client):
    user = _login(client, "a")
    a = Assessment.objects.create(user=user, kind="GAD7", answers=[3] * 7, total=21, band="severe")
    html = client.get(f"/assessments/result/{a.pk}/").content.decode()
    assert "Talking to someone could help" in html and "tel:14416" in html
    assert "not a diagnosis" in html


@pytest.mark.django_db
def test_seeded_style_band_with_space_gets_a_label(client):
    user = _login(client, "a")
    a = Assessment.objects.create(user=user, kind="PHQ9", answers=[2] * 8 + [0], total=16, band="moderately severe")
    html = client.get(f"/assessments/result/{a.pk}/").content.decode()
    assert "moderately high range" in html and "Talking to someone could help" in html


@pytest.mark.django_db
def test_nav_has_questionnaires_link(client):
    _login(client, "a")
    assert 'href="/assessments/"' in client.get("/").content.decode()


@pytest.mark.django_db
def test_user_deletion_cascades(client):
    user = _login(client, "a")
    Assessment.objects.create(user=user, kind="GAD7", answers=[1] * 7, total=7, band="mild")
    user.delete()
    assert Assessment.objects.count() == 0


@pytest.mark.django_db
def test_research_and_dashboard_contract_names_match():
    from research import sources
    assert sources.problems(("assessment",)) == []
