"""Serve a real replay tape from an isolated PostgreSQL database for Playwright."""

import os
import signal
import sys
from datetime import timedelta
from pathlib import Path
from time import monotonic
from unittest.mock import patch

import django
from django.conf import settings
from django.core.management import call_command
from django.test.runner import DiscoverRunner
from django.utils import timezone


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    from market.models import MarketSession
    from market.tapes import approve_tape

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    settings.DATABASES["default"]["TEST"]["NAME"] = f"dmr_playwright_{os.getpid()}"
    runner = DiscoverRunner(verbosity=0)
    databases = runner.setup_databases()
    try:
        call_command("generate_dmr_tape", "2026-11-27", verbosity=0)
        session = MarketSession.objects.get()
        with patch.object(timezone, "now", lambda: session.opens_at - timedelta(seconds=1)):
            approve_tape(session.pk)

        elapsed_from = monotonic()

        def live_time():
            return session.opens_at + timedelta(seconds=2100 + monotonic() - elapsed_from)

        # Shift only the replay publication clock; other endpoints use the real time.
        with patch("market.views.timezone", wraps=timezone) as replay_clock:
            replay_clock.now.side_effect = live_time
            call_command("runserver", "127.0.0.1:8012", use_reloader=False)
    finally:
        runner.teardown_databases(databases)


if __name__ == "__main__":
    main()
