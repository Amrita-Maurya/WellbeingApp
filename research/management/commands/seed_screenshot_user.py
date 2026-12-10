"""Create ONE clearly simulated demo account with ~5 weeks of history, for paper screenshots.

    python manage.py seed_screenshot_user              # creates user "demo_showcase"
    python manage.py seed_screenshot_user --password "..." 
    python manage.py seed_screenshot_user --remove     # deletes it and everything linked to it

It writes only through the normal models (no UI or template changes). The account has research use
switched OFF, so it never appears in the research dashboard or exports. State in the paper that the
screenshots use simulated data.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import ConsentRecord, User
from assessments.instruments import band_for
from assessments.models import Assessment
from exercises.models import ExerciseSession
from research.demo_story import build_assessments, build_checkins, build_sessions
from tracking.models import CheckIn

USERNAME = "demo_showcase"


class Command(BaseCommand):
    help = "Create (or remove) one simulated demo account with realistic history for screenshots."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="Showcase-Demo-2026!")
        parser.add_argument("--remove", action="store_true")

    def handle(self, *args, **opts):
        existing = User.objects.filter(username=USERNAME)
        if opts["remove"]:
            n, _ = existing.delete()
            self.stdout.write(self.style.SUCCESS(f"Removed {USERNAME} and linked rows ({n} objects)."))
            return
        if existing.exists():
            raise CommandError(f"{USERNAME} already exists. Run with --remove first.")

        today = timezone.localdate()
        at = lambda day, hour: timezone.make_aware(datetime.combine(day, time(hour, 15)))

        with transaction.atomic():
            user = User(username=USERNAME, is_adult_confirmed=True, date_joined=at(today, 8))
            user.set_password(opts["password"])
            user.save()
            joined = at(today - timedelta(days=42), 8)
            User.objects.filter(pk=user.pk).update(date_joined=joined)
            consent = ConsentRecord.objects.create(user=user, version=settings.CONSENT_VERSION, research_use=False)
            ConsentRecord.objects.filter(pk=consent.pk).update(created_at=joined)

            checkins = build_checkins(today)
            CheckIn.objects.bulk_create([
                CheckIn(user=user, date=c["date"], mood=c["mood"], energy=c["energy"], stress=c["stress"],
                        sleep_hours=Decimal(str(c["sleep_hours"])), tags=[], note="")
                for c in checkins
            ])

            for a in build_assessments(today):
                row = Assessment.objects.create(
                    user=user, kind=a["kind"], answers=a["answers"], total=a["total"],
                    band=band_for(a["kind"], a["total"]),
                    item9=a["answers"][8] if a["kind"] == "PHQ9" else None,
                )
                Assessment.objects.filter(pk=row.pk).update(created_at=at(a["date"], a["hour"]))  # auto_now_add

            sessions = build_sessions(today, checkins)
            for s in sessions:
                row = ExerciseSession.objects.create(
                    user=user, exercise_slug=s["slug"], mood_before=s["mood_before"],
                    mood_after=s["mood_after"], helpful=s["helpful"], payload={},
                )
                ExerciseSession.objects.filter(pk=row.pk).update(created_at=at(s["date"], s["hour"]))

        self.stdout.write(self.style.SUCCESS(
            f"Created SIMULATED user '{USERNAME}': {len(checkins)} check-ins, 8 questionnaires, "
            f"{len(sessions)} exercise sessions. Log in with that username and the password above."))
