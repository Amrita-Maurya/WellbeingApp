"""De-identified CSV exports (opted-in users only).

Each row carries `participant`, a random code from ResearchSubject, never the username
or user id. Free text (check-in notes), questionnaire item answers and the PHQ-9 item 9
answer are never exported. Dates only, no times, to make linking by timestamp harder.
"""
import csv
import io

from . import sources
from .aggregates import participants, to_date
from .models import ResearchSubject, new_pseudonym

from tracking.models import TAG_VALUES, CheckIn

DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Stop spreadsheet formula injection from text values."""
    if isinstance(value, str) and value.startswith(DANGEROUS_START):
        return "'" + value
    return value


def pseudonyms_for(user_ids):
    ids = list(user_ids)
    have = dict(ResearchSubject.objects.filter(user_id__in=ids).values_list("user_id", "pseudonym"))
    missing = [u for u in ids if u not in have]
    if missing:
        ResearchSubject.objects.bulk_create(
            [ResearchSubject(user_id=u, pseudonym=new_pseudonym()) for u in missing], ignore_conflicts=True
        )
        have = dict(ResearchSubject.objects.filter(user_id__in=ids).values_list("user_id", "pseudonym"))
    return have


def _checkins(people, codes):
    yield ["participant", "is_simulated", "date", "mood", "energy", "stress", "sleep_hours", "tags"]
    qs = CheckIn.objects.filter(user_id__in=list(people)).order_by("date", "pk")
    for uid, day, mood, energy, stress, sleep, tags in qs.values_list(
        "user_id", "date", "mood", "energy", "stress", "sleep_hours", "tags"
    ):
        kept = [t for t in (tags or []) if t in TAG_VALUES]
        yield [codes[uid], people[uid][1], day.isoformat(), mood, energy, stress,
               "" if sleep is None else sleep, ";".join(kept)]


def _assessments(people, codes):
    yield ["participant", "is_simulated", "date", "instrument", "score"]
    src = sources.source("assessment")
    for uid, kind, score, when in sorted(src.rows(people, "user", "kind", "score", "when"), key=lambda r: r[3]):
        yield [codes[uid], people[uid][1], to_date(when).isoformat(), safe_cell(str(kind)), score]


def _sessions(people, codes):
    yield ["participant", "is_simulated", "date", "exercise", "mood_before", "mood_after"]
    src = sources.source("session")
    from .aggregates import _exercise_labels

    rows = sorted(src.rows(people, "user", "exercise", "before", "after", "when"), key=lambda r: r[4])
    labels = _exercise_labels(src, {r[1] for r in rows})
    for uid, ex, before, after, when in rows:
        yield [codes[uid], people[uid][1], to_date(when).isoformat(), safe_cell(labels.get(ex, str(ex))),
               "" if before is None else before, "" if after is None else after]


def _events(people, codes):
    yield ["participant", "is_simulated", "date", "trigger_type"]
    src = sources.source("event")
    for uid, trigger, when in sorted(src.rows(people, "user", "trigger", "when"), key=lambda r: r[2]):
        yield [codes[uid], people[uid][1], to_date(when).isoformat(), safe_cell(str(trigger))]


DATASETS = {
    "checkins": (_checkins, None),
    "assessments": (_assessments, "assessment"),
    "exercise_sessions": (_sessions, "session"),
    "safety_events": (_events, "event"),
}


def available(name):
    needs = DATASETS[name][1]
    return needs is None or sources.source(needs) is not None


def build_csv(name, include_demo=True):
    people = participants(include_demo)
    codes = pseudonyms_for(people)
    out = io.StringIO()
    writer = csv.writer(out)
    for row in DATASETS[name][0](people, codes):
        writer.writerow(row)
    return out.getvalue()
