"""Plan for ONE simulated, clearly labelled demo user used for paper screenshots.

Pure Python (no Django) so it can be tested on its own. The story is a gradual, realistic
improvement over about five weeks: moods rise, stress falls, sleep lengthens, the PHQ-9 and GAD-7
scores fall, and exercises are used on more and more days. Fixed seed: same data every run.
"""
import random
from datetime import timedelta

SEED = 20261205
CHECKIN_DAYS = 34          # days of history, ending today
SKIP_CHANCE = 0.2          # a few missed days, like a real person
ALWAYS_PRESENT_LAST = 9    # last 9 days all present -> a visible streak

# (days ago, PHQ-9 total, GAD-7 total), questionnaires roughly every two weeks (the app's retake rule)
PHQ9 = [(41, 13), (27, 11), (13, 8), (2, 5)]
GAD7 = [(41, 12), (27, 9), (13, 7), (2, 5)]

# Days ago on which an exercise was used (some days have two). 16 distinct days -> a full garden.
SESSION_DAYS = [30, 28, 26, 24, 22, 21, 19, 17, 15, 13, 11, 9, 7, 5, 3, 1]
EXTRA_SECOND_SESSION = {21, 13, 7, 3}

# Exercise slugs exist in exercises/library.json. Most-used first.
SLUG_CYCLE = ["paced-breathing", "grounding", "three-good-things", "paced-breathing", "thought-record",
              "behavioural-activation", "sleep-wind-down", "paced-breathing", "grounding"]
SLUG_HOUR = {"paced-breathing": 9, "grounding": 13, "three-good-things": 20, "thought-record": 18,
             "behavioural-activation": 11, "sleep-wind-down": 22}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def split_total(total, n_items, rng):
    """Spread a total over n items (0-3 each) so the item answers add up to it."""
    items = [0] * n_items
    for _ in range(min(total, 3 * n_items)):
        items[rng.choice([i for i, v in enumerate(items) if v < 3])] += 1
    return items


def build_checkins(today):
    rng = random.Random(SEED)
    rows = []
    for i in range(CHECKIN_DAYS):
        days_ago = CHECKIN_DAYS - 1 - i
        if days_ago >= ALWAYS_PRESENT_LAST and rng.random() < SKIP_CHANCE:
            continue
        t = i / (CHECKIN_DAYS - 1)                      # 0 -> 1 over the period
        mood = clamp(round(2.2 + 2.3 * t + rng.gauss(0, 0.4)), 1, 5)
        energy = clamp(round(2.1 + 2.1 * t + rng.gauss(0, 0.45)), 1, 5)
        stress = clamp(round(4.2 - 2.3 * t + rng.gauss(0, 0.45)), 1, 5)
        sleep = clamp(round((5.2 + 2.3 * t + rng.gauss(0, 0.45)) * 2) / 2, 4, 9)
        rows.append({"date": today - timedelta(days=days_ago), "mood": mood, "energy": energy,
                     "stress": stress, "sleep_hours": sleep})
    return rows


def build_assessments(today):
    rng = random.Random(SEED + 1)
    out = []
    for kind, series, n_items in (("PHQ9", PHQ9, 8), ("GAD7", GAD7, 7)):
        for days_ago, total in series:
            answers = split_total(total, n_items, rng)
            if kind == "PHQ9":
                answers = answers + [0]                 # item 9 (safety item) stays 0
            out.append({"kind": kind, "total": total, "answers": answers,
                        "date": today - timedelta(days=days_ago), "hour": 19})
    return out


def build_sessions(today, checkins):
    rng = random.Random(SEED + 2)
    mood_by_date = {c["date"]: c["mood"] for c in checkins}
    out, k = [], 0
    for days_ago in SESSION_DAYS:
        day = today - timedelta(days=days_ago)
        n = 2 if days_ago in EXTRA_SECOND_SESSION else 1
        for _ in range(n):
            slug = SLUG_CYCLE[k % len(SLUG_CYCLE)]
            k += 1
            before = clamp(mood_by_date.get(day, 3) - rng.choice([0, 1, 1]), 1, 4)
            after = clamp(before + rng.choice([1, 1, 1, 2]), 2, 5)
            out.append({"slug": slug, "date": day, "hour": SLUG_HOUR[slug] + (1 if n == 2 and out and out[-1]["date"] == day else 0),
                        "mood_before": before, "mood_after": after, "helpful": rng.choice([3, 4, 4, 5])})
    return out
