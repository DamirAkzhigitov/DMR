import json
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from trading.monitoring import session_check, worker_check


class Command(BaseCommand):
    help = "Read private DMR tape, matcher and settlement diagnostics as JSON (no state changes)."

    def add_arguments(self, parser):
        parser.add_argument("date", nargs="?", type=date.fromisoformat, metavar="YYYY-MM-DD")
        parser.add_argument(
            "--max-heartbeat-age",
            type=int,
            metavar="SECONDS",
            help="Flag worker success older than this caller-supplied age; no default threshold.",
        )

    def handle(self, *args, **options):
        max_age = options["max_heartbeat_age"]
        if max_age is not None and max_age <= 0:
            raise CommandError("--max-heartbeat-age must be positive.")
        now = timezone.now()
        try:
            report = {
                "session": session_check(now, options["date"]),
                "worker": worker_check(max_age),
            }
        except DatabaseError:
            raise CommandError("DMR diagnostics unavailable: database check failed.") from None
        self.stdout.write(json.dumps(report))
