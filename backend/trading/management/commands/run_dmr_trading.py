from time import sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from trading.engine import run_pass
from trading.monitoring import record_worker_success


class Command(BaseCommand):
    help = "Match orders on released DMR ticks and settle closed sessions."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one pass instead of polling.")

    def handle(self, *args, **options):
        try:
            while True:
                close_old_connections()
                run_pass(timezone.now())
                record_worker_success(timezone.now())
                if options["once"]:
                    return
                sleep(0.5)
        except KeyboardInterrupt:
            return
        except Exception:
            raise CommandError("DMR worker pass failed; check private diagnostics.") from None
