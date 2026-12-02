from datetime import timedelta

from django.db.models import Avg

from .models import CheckIn

FIELDS = ("mood", "energy", "stress", "sleep_hours")


def compute_streak(dates, today):
    """Consecutive days with a check-in. If today has none yet, the streak that
    ended yesterday still counts, so it doesn't show 0 before the user checks in."""
    days = set(dates)
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def _averages(user, start, end):
    qs = CheckIn.objects.filter(user=user, date__range=(start, end))
    agg = qs.aggregate(**{f: Avg(f) for f in FIELDS})
    out = {f: (round(float(v), 1) if v is not None else None) for f, v in agg.items()}
    out["count"] = qs.count()
    return out


def weekly_averages(user, today):
    """This week = last 7 days including today; last week = the 7 days before."""
    this_week = _averages(user, today - timedelta(days=6), today)
    last_week = _averages(user, today - timedelta(days=13), today - timedelta(days=7))
    return this_week, last_week


def week_summary(this_week, last_week):
    """Gentle wording, no alarm language."""
    if not this_week["count"]:
        return "No check-ins this week yet. Whenever you're ready."
    if not last_week["count"] or this_week["mood"] is None or last_week["mood"] is None:
        return "Keep checking in and a picture of your weeks will start to appear."
    delta = (this_week["mood"] - last_week["mood"]) - (
        (this_week["stress"] or 0) - (last_week["stress"] or 0)
    )
    if delta <= -0.75:
        return "This week felt a bit harder than last week. Be kind to yourself."
    if delta >= 0.75:
        return "This week felt a bit lighter than last week."
    return "This week felt much like last week."


def chart_series(user, today, days=30):
    """Parallel lists over the last `days` days; None where no check-in exists."""
    start = today - timedelta(days=days - 1)
    by_date = {c.date: c for c in CheckIn.objects.filter(user=user, date__gte=start)}
    labels, series = [], {f: [] for f in FIELDS}
    for i in range(days):
        d = start + timedelta(days=i)
        labels.append(d.strftime("%d %b"))
        c = by_date.get(d)
        for f in FIELDS:
            v = getattr(c, f) if c else None
            series[f].append(float(v) if v is not None else None)
    return {"labels": labels, **series}
