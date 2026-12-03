from django.core.management.base import BaseCommand

from research import sources


class Command(BaseCommand):
    help = "Check that the models/fields the research app reads exist (see research/sources.py)."

    def handle(self, *args, **options):
        bad = sources.problems(("checkin", "assessment", "session", "event"))
        for p in bad:
            self.stdout.write(self.style.WARNING("MISMATCH: " + p))
        if not bad:
            self.stdout.write(self.style.SUCCESS("All research sources match."))
