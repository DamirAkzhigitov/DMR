"""Serve two real DMR sessions from an isolated PostgreSQL database for Playwright."""

import os
import signal
import sys
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

import django
from django.conf import settings
from django.core.management import call_command
from django.http import HttpResponse
from django.test.runner import DiscoverRunner
from django.urls import path
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    from accounts.models import User
    from config.urls import urlpatterns
    from market.calendar import session_hours
    from market.models import MarketSession
    from market.tapes import approve_tape
    from trading.engine import finalize, run_pass
    from trading.models import DailyAccount, DailyResult, TradingSession

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    settings.DATABASES["default"]["TEST"]["NAME"] = f"dmr_playwright_{os.getpid()}"
    runner = DiscoverRunner(verbosity=0)
    databases = runner.setup_databases()
    try:
        for day in ("2026-11-27", "2026-11-30"):
            call_command("generate_dmr_tape", day, verbosity=0)
        first, second = MarketSession.objects.order_by("date")
        for session in (first, second):
            before_open = session.opens_at - timedelta(seconds=1)
            with patch.object(timezone, "now", return_value=before_open):
                approve_tape(session.pk)
        for handle in ("playwright_trader", "playwright_other"):
            User.objects.create_user(
                f"{handle}@example.test",
                handle,
                "fixture-only-password",
                is_verified=True,
            )

        competitors = [
            User.objects.create_user(f"{handle}@example.test", handle, is_verified=True)
            for handle in ("Coral", "Spruce", "Topaz")
        ]
        for days_earlier, results in (
            (4, (800_000,)),
            (3, (-10_000_000,)),
            (2, (-125_000, 250_000, 250_000)),
        ):
            day = first.date - timedelta(days=days_earlier)
            hours = session_hours(day)
            tape = MarketSession.objects.create(
                date=day,
                opens_at=hours.opens_at,
                closes_at=hours.closes_at,
                approved_at=hours.opens_at - timedelta(seconds=1),
            )
            session = TradingSession.objects.create(market_session=tape)
            for player, pnl in zip(competitors, results, strict=False):
                account = DailyAccount.objects.create(
                    session=session, player=player, closed_at=tape.closes_at
                )
                DailyResult.objects.create(
                    account=account, pnl_units=pnl, player_fills=1, automatic_fills=1
                )
            finalize(session.pk, tape.closes_at)
            if days_earlier == 3:
                TradingSession.objects.filter(pk=session.pk).update(voided_at=tape.closes_at)

        start = (first.opens_at + timedelta(seconds=2100), monotonic())
        moments = {
            "live": first.opens_at + timedelta(seconds=2100),
            "close": first.closes_at,
            "next": second.opens_at + timedelta(seconds=2100),
        }

        def live_time():
            anchor, started = start
            return anchor + timedelta(seconds=monotonic() - started)

        @csrf_exempt
        def step(request, stage):
            nonlocal start
            if request.method != "POST" or stage not in moments:
                return HttpResponse(status=404)
            start = (moments[stage], monotonic())
            run_pass(live_time())
            return HttpResponse(status=204)

        # The clock control exists only in the isolated, loopback test server URLconf.
        urlpatterns.append(path("__playwright/clock/<str:stage>/", step))
        with ExitStack() as stack:
            for module in ("market.views", "trading.views", "trading.engine"):
                stack.enter_context(patch(f"{module}.timezone", SimpleNamespace(now=live_time)))
            call_command("runserver", "127.0.0.1:8012", use_reloader=False)
    finally:
        runner.teardown_databases(databases)


if __name__ == "__main__":
    main()
