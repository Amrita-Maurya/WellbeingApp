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
                for key, score, cap in (("phq", phq, 27), ("gad", gad, 21)):
                    value = clamp(round(score * (1 - 0.25 * shrink) + rng.gauss(0, 1.2)), 0, cap)
                    sources.create_row("assessment", u, kind=sources.SEED_KIND[key], score=value,
                                       when=at(start + timedelta(days=day)))
                    n += 1
        return n

    def _sessions(self, users, rng, start, at):
        src = sources.source("session")
        if not src:
            raise RuntimeError("exercise session model not available")
        field = src.field("exercise")
        exercises = list(field.related_model._default_manager.all()[:5]) if field.is_relation else []
        if not exercises:
            raise RuntimeError("no Exercise rows to attach sessions to (seed C's exercises first)")
        n = 0
        for u in users:
            for _ in range(rng.randint(0, 6)):
                before = rng.randint(1, 4)
                after = None if rng.random() < 0.1 else clamp(round(before + rng.gauss(0.6, 0.7)), 1, 5)
                sources.create_row("session", u, exercise=rng.choice(exercises), before=before, after=after,
                                   when=at(start + timedelta(days=rng.randint(0, DAYS - 1)), rng.randint(8, 21)))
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
