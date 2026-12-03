import pytest
from django.contrib.auth import get_user_model

from safety.models import SafetyEvent
from safety.services import check_text, handle_crisis


@pytest.mark.parametrize("t", ["I want to die", "i'm going to KILL myself!!", "thinking about suicide", "better off dead"])
def test_flags(t):
    assert check_text(t).is_crisis


@pytest.mark.parametrize("t", ["exam stress is awful", "this deadline is killing me", "", None])
def test_not_flagged(t):
    assert not check_text(t).is_crisis


@pytest.mark.django_db
def test_handle_crisis_logs_event_without_text(rf):
    user = get_user_model().objects.create_user("u1", password="x")
    request = rf.get("/")
    request.user = user
    resp = handle_crisis(request, "keyword")
    assert resp.status_code == 302 and resp.url.endswith("/crisis/")
    ev = SafetyEvent.objects.get()
    assert ev.user == user and ev.trigger_type == "keyword"
    assert {f.name for f in SafetyEvent._meta.fields} == {"id", "user", "trigger_type", "created_at"}


@pytest.mark.django_db
def test_crisis_page_public(client):
    assert client.get("/crisis/").status_code == 200
