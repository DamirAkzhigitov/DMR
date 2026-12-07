from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from market.calendar import CalendarUnavailable, session_hours
from market.tapes import generate_tape


class Command(BaseCommand):
    help = "Generate private DMR tape drafts for an inclusive range of reviewed exchange dates."

    def add_arguments(self, parser):
        parser.add_argument("date", type=date.fromisoformat, metavar="YYYY-MM-DD")
        parser.add_argument("--through", type=date.fromisoformat, metavar="YYYY-MM-DD")

    def handle(self, *args, **options):
        start = options["date"]
        end = options["through"] or start
        if end < start:
            raise CommandError("--through must be on or after the start date.")
        try:
            session_hours(start)
            session_hours(end)
        except CalendarUnavailable as error:
            raise CommandError(str(error)) from error
        for offset in range((end - start).days + 1):
            day = start + timedelta(days=offset)
            if session_hours(day) is None:
                self.stdout.write(f"{day}: exchange closed")
            elif generate_tape(day):
                self.stdout.write(self.style.SUCCESS(f"{day}: draft generated; approval required"))
            else:
                self.stdout.write(f"{day}: tape already exists; unchanged")
