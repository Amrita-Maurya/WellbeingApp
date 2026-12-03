"""Dashboard numbers. Everything is a group statistic and every group is checked.

Rules enforced here:
  * Only users whose LATEST consent record has research_use=True are counted at all.
  * A group with fewer than MIN_GROUP distinct users is suppressed: its numbers are
    replaced by None before they leave this module, so templates cannot show them.
  * No totals are produced that would let a reader subtract a suppressed cell.
  * Only numeric/category columns are read. Notes and questionnaire answers are never queried.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.conf import settings
from django.db.models import OuterRef, Subquery
from django.utils import timezone

from accounts.models import ConsentRecord, User
from tracking.models import CheckIn

from . import sources
from .models import ResearchSubject

MIN_GROUP = max(5, getattr(settings, "RESEARCH_MIN_GROUP", 5))  # never below 5
WINDOW_DAYS = 28


def to_date(value):
    if isinstance(value, datetime):
        return (timezone.localtime(value) if timezone.is_aware(value) else value).date()
    return value


def cell(value, n_users, digits=None):
    """One displayable number. value is None when the group is too small."""
    if n_users < MIN_GROUP:
        return {"value": None, "n": None, "suppressed": n_users > 0}
    if digits is not None and value is not None:
        value = round(value, digits)
    return {"value": value, "n": n_users, "suppressed": False}


def participants(include_demo=True):
    """{user_id: (joined_date, is_demo)} for users who opted in to research."""
    latest = ConsentRecord.objects.filter(user=OuterRef("pk")).order_by("-created_at", "-id")
    opted = User.objects.annotate(opt=Subquery(latest.values("research_use")[:1])).filter(opt=True)
    demo_ids = set(ResearchSubject.objects.filter(is_demo=True).values_list("user_id", flat=True))
    out = {}
    for uid, joined in opted.values_list("pk", "date_joined"):
        is_demo = uid in demo_ids
        if is_demo and not include_demo:
            continue
        out[uid] = (to_date(joined), is_demo)
    return out


def _activity_by_day(ids, start):
    by_day = defaultdict(set)
    for uid, day in CheckIn.objects.filter(user_id__in=ids, date__gte=start).values_list("user_id", "date"):
        by_day[day].add(uid)
    for name in ("session", "assessment"):
        src = sources.source(name)
        if src:
            for uid, when in src.rows(ids, "user", "when"):
                if to_date(when) >= start:
                    by_day[to_date(when)].add(uid)
    return by_day


def daily_active(ids, today):
    start = today - timedelta(days=WINDOW_DAYS - 1)
    by_day = _activity_by_day(ids, start)
    return [
        {"date": start + timedelta(days=i),
         "users": cell(len(by_day[start + timedelta(days=i)]), len(by_day[start + timedelta(days=i)]))}
        for i in range(WINDOW_DAYS)
    ]


def completion(people, today):
    """Share of eligible days with a check-in, per 7-day block and overall (28 days)."""
    start = today - timedelta(days=WINDOW_DAYS - 1)
    done_days = set(
        CheckIn.objects.filter(user_id__in=list(people), date__gte=start).values_list("user_id", "date")
    )

    def rate(a, b):
        done = eligible = n = 0
        for uid, (joined, _) in people.items():
            first = max(a, joined)
            if first > b:
                continue
            days = (b - first).days + 1
            done += sum((uid, first + timedelta(k)) in done_days for k in range(days))
            eligible += days
            n += 1
        return cell(100 * done / eligible if eligible else 0, n, digits=1)

    blocks = []
    for w in range(WINDOW_DAYS // 7):
        a = start + timedelta(days=7 * w)
        blocks.append({"from": a, "to": a + timedelta(days=6), "rate": rate(a, a + timedelta(days=6))})
    return {"overall": rate(start, today), "weeks": blocks}


def _exercise_labels(src, exercise_ids):
    """Readable names. exercise_slug is a plain string, so look the title up in C's library."""
    field = src.field("exercise")
    if field.is_relation and field.related_model:
        objs = field.related_model._default_manager.filter(pk__in=exercise_ids)
        return {o.pk: str(o) for o in objs}
    try:
        from exercises.services import get_exercise
    except Exception:
        get_exercise = None
    labels = {}
    for slug in exercise_ids:
        title = None
        if get_exercise:
            try:
                ex = get_exercise(slug)
                title = ex.get("title") if isinstance(ex, dict) else getattr(ex, "title", None)
            except Exception:
                title = None
        labels[slug] = str(title or slug)
    return labels


def exercises(ids):
    src = sources.source("session")
    if not src:
        return []
    rows = src.rows(ids, "user", "exercise", "before", "after")
    users, counts = defaultdict(set), defaultdict(int)
    per_user = defaultdict(lambda: defaultdict(lambda: ([], [])))
    for uid, ex, before, after in rows:
        users[ex].add(uid)
        counts[ex] += 1
        if before is not None and after is not None:
            per_user[ex][uid][0].append(before)
            per_user[ex][uid][1].append(after)
    labels = _exercise_labels(src, list(users))
    out = []
    for ex in sorted(users, key=lambda e: labels.get(e, str(e))):
        mean = lambda xs: sum(xs) / len(xs)
        pairs = [(mean(b), mean(a)) for b, a in per_user[ex].values()]  # one value per user
        n_mood = len(pairs)
        before = cell(mean([p[0] for p in pairs]) if pairs else 0, n_mood, 2)
        after = cell(mean([p[1] for p in pairs]) if pairs else 0, n_mood, 2)
        delta = None
        if not before["suppressed"] and before["value"] is not None:
            delta = round(after["value"] - before["value"], 2)
        out.append({
            "label": labels.get(ex, str(ex)),
            "sessions": cell(counts[ex], len(users[ex])),
            "mood_before": before, "mood_after": after, "mood_delta": delta,
        })
    return out


def assessments(ids):
    src = sources.source("assessment")
    if not src:
        return []
    by_kind = {"PHQ-9": defaultdict(list), "GAD-7": defaultdict(list)}
    for uid, kind, score, when in src.rows(ids, "user", "kind", "score", "when"):
        k = str(kind).lower()
        label = "PHQ-9" if "phq" in k else "GAD-7" if "gad" in k else None
        if label and score is not None:
            by_kind[label][uid].append((when, score))
    out = []
    for label, per_user in by_kind.items():
        firsts, lasts = [], []
        for items in per_user.values():
            if len(items) >= 2:  # need two time points to compare
                items.sort(key=lambda t: t[0])
                firsts.append(items[0][1])
                lasts.append(items[-1][1])
        n = len(firsts)
        mean = lambda xs: sum(xs) / len(xs) if xs else 0
        first, latest = cell(mean(firsts), n, 1), cell(mean(lasts), n, 1)
        out.append({"label": label, "first": first, "latest": latest})
    return out


def safety_events(ids, today):
    src = sources.source("event")
    if not src:
        return None
    start = today - timedelta(days=WINDOW_DAYS - 1)
    groups = defaultdict(lambda: defaultdict(lambda: [0, set()]))  # day -> trigger -> [events, users]
    for uid, trigger, when in src.rows(ids, "user", "trigger", "when"):
        day = to_date(when)
        if day >= start:
            g = groups[day][str(trigger)]
            g[0] += 1
            g[1].add(uid)
    triggers = sorted({t for d in groups.values() for t in d})
    days = []
    for day in sorted(groups, reverse=True):
        days.append({"date": day, "cells": [
            cell(groups[day][t][0], len(groups[day][t][1])) if t in groups[day] else None
            for t in triggers
        ]})
    return {"triggers": triggers, "days": days}


def build_dashboard(include_demo=True, today=None):
    today = today or timezone.localdate()
    people = participants(include_demo)
    ids = list(people)
    return {
        "today": today,
        "min_group": MIN_GROUP,
        "window_days": WINDOW_DAYS,
        "include_demo": include_demo,
        "has_demo": any(is_demo for _, is_demo in people.values()),
        "unavailable": sources.problems(),
        "users": cell(len(ids), len(ids)),
        "daily_active": daily_active(ids, today),
        "completion": completion(people, today),
        "exercises": exercises(ids),
        "assessments": assessments(ids),
        "safety": safety_events(ids, today),
    }
