import random
import secrets
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import ConsentRecord, User
from research import sources
from research.models import ResearchSubject
from tracking.models import TAG_VALUES, CheckIn

SEED = 20260101  # fixed: same simulated values every run
N_USERS = 30
DAYS = 28


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# Used only if exercises.services.list_exercises() is not available yet.
FALLBACK_SLUGS = ["paced-breathing", "grounding-54321", "thought-record",
                  "behavioural-activation", "three-good-things", "sleep-wind-down"]
BANDS = {
    "PHQ9": [(4, "minimal"), (9, "mild"), (14, "moderate"), (19, "moderately severe"), (27, "severe")],
    "GAD7": [(4, "minimal"), (9, "mild"), (14, "moderate"), (21, "severe")],
}


def band_for(kind, total):
    return next(name for top, name in BANDS[kind] if total <= top)


def split_total(total, n_items, rng):
    """Spread a total over n items (0-3 each) so the item answers add up to it."""
    items = [0] * n_items
    for _ in range(min(total, 3 * n_items)):
        choices = [i for i, v in enumerate(items) if v < 3]
        items[rng.choice(choices)] += 1
    return items


def exercise_slugs():
    try:
        from exercises.services import list_exercises

        slugs = [e["slug"] if isinstance(e, dict) else e.slug for e in list_exercises()]
    except Exception:
        slugs = []
    return slugs or FALLBACK_SLUGS


class Command(BaseCommand):
    help = "Create 30 clearly SIMULATED demo users (demo_001..demo_030) with 4 weeks of data."

    def handle(self, *args, **options):
        if ResearchSubject.objects.filter(is_demo=True).exists():
            raise CommandError("Demo data already exists. Run `python manage.py remove_demo_data` first.")
        rng = random.Random(SEED)
        today = timezone.localdate()
        start = today - timedelta(days=DAYS - 1)
        at = lambda day, hour=12: timezone.make_aware(datetime.combine(day, time(hour)))

        with transaction.atomic():
            users = []
            for i in range(1, N_USERS + 1):
                u = User(username=f"demo_{i:03d}", is_adult_confirmed=True, date_joined=at(start, 8))
                u.set_unusable_password()  # nobody can log in as a demo user
                u.save()
                ConsentRecord.objects.create(user=u, version=settings.CONSENT_VERSION, research_use=True)
                ResearchSubject.objects.create(user=u, pseudonym=secrets.token_hex(16), is_demo=True)
                users.append(u)
            self._checkins(users, rng, start)
        counts = {"users": len(users), "check-ins": CheckIn.objects.filter(user__in=users).count()}
        for label, fn in (("assessments", self._assessments), ("exercise sessions", self._sessions),
                          ("safety events", self._events)):
            try:
                with transaction.atomic():
                    counts[label] = fn(users, rng, start, at)
            except Exception as exc:  # other people's models: report, don't crash the whole seed
                self.stderr.write(self.style.WARNING(f"Skipped {label}: {exc!r}. Check research/sources.py."))
        self.stdout.write(self.style.SUCCESS("Created SIMULATED demo data: " + ", ".join(f"{v} {k}" for k, v in counts.items())))

    def _checkins(self, users, rng, start):
        rows = []
        for u in users:
            base, trend, adherence = rng.uniform(2.2, 3.8), rng.uniform(-0.01, 0.035), rng.uniform(0.45, 0.95)
            for d in range(DAYS):
                if rng.random() > adherence:
                    continue
                mood = clamp(round(base + trend * d + rng.gauss(0, 0.8)), 1, 5)
                rows.append(CheckIn(
                    user=u, date=start + timedelta(days=d), mood=mood,
                    energy=clamp(round(mood + rng.gauss(0, 0.9)), 1, 5),
                    stress=clamp(round(6 - mood + rng.gauss(0, 0.9)), 1, 5),
                    sleep_hours=Decimal(str(clamp(round(rng.gauss(7, 1.1) * 2) / 2, 4, 10))),
                    tags=rng.sample(TAG_VALUES, rng.randint(0, 2)), note="",  # simulated data has no free text
                ))
        CheckIn.objects.bulk_create(rows)

    def _assessments(self, users, rng, start, at):
        if not sources.source("assessment"):
            raise RuntimeError("assessment model not available")
        n = 0
        for u in users:
            phq, gad = rng.randint(4, 17), rng.randint(3, 15)
            for step, day in ((0, 0), (1, DAYS - 1)):
                if step == 1 and rng.random() < 0.3:
                    continue  # some people never repeat the questionnaire
                shrink = 0 if step == 0 else rng.uniform(0.6, 1.0)
                for key, score, cap in (("phq", phq, 24), ("gad", gad, 21)):  # PHQ-9: item 9 stays 0
                    total = clamp(round(score * (1 - 0.25 * shrink) + rng.gauss(0, 1.2)), 0, cap)
                    kind = sources.SEED_KIND[key]
                    answers = split_total(total, 8, rng) + [0] if key == "phq" else split_total(total, 7, rng)
                    sources.create_row(
                        "assessment", u, kind=kind, score=total, when=at(start + timedelta(days=day)),
                        extra={"answers": answers, "band": band_for(kind, total),
                               "item9": 0 if key == "phq" else None},
                    )
                    n += 1
        return n

    def _sessions(self, users, rng, start, at):
        src = sources.source("session")
        if not src:
            raise RuntimeError("exercise session model not available")
        field = src.field("exercise")
        if field.is_relation:  # tolerate an FK version of the field
            choices = list(field.related_model._default_manager.all()[:5])
            if not choices:
                raise RuntimeError("no Exercise rows to attach sessions to")
        else:
            choices = exercise_slugs()
        n = 0
        for u in users:
            for _ in range(rng.randint(0, 6)):
                before = rng.randint(1, 4)
                after = None if rng.random() < 0.1 else clamp(round(before + rng.gauss(0.6, 0.7)), 1, 5)
                sources.create_row("session", u, exercise=rng.choice(choices), before=before, after=after,
                                   when=at(start + timedelta(days=rng.randint(0, DAYS - 1)), rng.randint(8, 21)),
                                   extra={"helpful": rng.randint(2, 5), "payload": {}})
                n += 1
        return n

    def _events(self, users, rng, start, at):
        if not sources.source("event"):
            raise RuntimeError("safety event model not available")
        n = 0
        for u in users:
            for d in range(DAYS):
                p = 0.30 if d == 20 else 0.04  # one stressful day so the demo shows a visible group
                if rng.random() < p:
                    sources.create_row("event", u, trigger=rng.choice(["keyword", "keyword", "phq9_item9"]),
                                       when=at(start + timedelta(days=d), 20))
                    n += 1
        return n
