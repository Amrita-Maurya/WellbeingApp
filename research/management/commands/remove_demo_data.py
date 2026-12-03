from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Delete every simulated demo user and all rows linked to them (CASCADE). Real users are never touched."

    def handle(self, *args, **options):
        # Selected by the explicit marker, NOT by a "demo_" username prefix, so a real user
        # who happens to be called demo_something is safe.
        qs = User.objects.filter(research_subject__is_demo=True, is_staff=False, is_superuser=False)
        n = qs.count()
        qs.delete()
        self.stdout.write(self.style.SUCCESS(f"Removed {n} simulated demo users and their data."))
