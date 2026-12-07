from time import sleep

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from trading.engine import run_pass


class Command(BaseCommand):
    help = "Match orders on released DMR ticks and settle closed sessions."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one pass instead of polling.")

    def handle(self, *args, **options):
        try:
            while True:
                close_old_connections()
                run_pass(timezone.now())
                if options["once"]:
                    return
                sleep(0.5)
        except KeyboardInterrupt:
            return
