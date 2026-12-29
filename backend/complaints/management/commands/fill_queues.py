from django.core.management.base import BaseCommand, CommandError

from complaints import auto_assign
from complaints.models import Complaint


class Command(BaseCommand):
    help = "Assign waiting complaints to free officers. Safe to run at any time, or repeatedly."

    def handle(self, *args, **options):
        failed = auto_assign.retry(Complaint.objects.all())
        waiting = auto_assign.in_queue_order(Complaint.objects.all()).count()
        self.stdout.write(f"{waiting} complaints are still waiting for a free officer.")
        if failed:
            raise CommandError(f"{failed} queues could not be filled. The log says why.")
