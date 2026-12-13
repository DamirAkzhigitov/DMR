"""Clock-driven outage rehearsal against pytest-django's isolated PostgreSQL database."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, date, datetime
from io import StringIO
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import pytest
from accounts.models import User
from django.core.management import call_command
from django.db import connection
from django.utils import timezone
from market.calendar import SECOND
from market.models import MarketSession
from market.tapes import approve_tape, generate_tape
from rest_framework.test import APIClient
from trading.engine import OrderRequest, TradingError, submit_order
from trading.models import DailyResult, Fill, Order, TradingSession, TradingWorkerHeartbeat

BOARD = "/api/v1/leaderboard/"
BACKEND = Path(__file__).resolve().parents[1]
WORKER = """
import sys
from datetime import datetime
from unittest.mock import patch

from django.core.management import execute_from_command_line
from django.utils import timezone

with patch.object(timezone, 'now', return_value=datetime.fromisoformat(sys.argv[1])):
    execute_from_command_line(['manage.py', 'run_dmr_trading', *sys.argv[2:]])
"""


@pytest.fixture
def clock(monkeypatch):
    def set_time(now):
        monkeypatch.setattr(timezone, "now", lambda: now)

    return set_time


def tape(day, clock, monkeypatch, *, approve=True):
    # Freeze entropy as well as time so expected crossings are reproducible.
    with monkeypatch.context() as patch:
        patch.setattr("market.tapes.secrets.token_hex", lambda size: "00" * size)
        generate_tape(date.fromisoformat(day))
    session = MarketSession.objects.get(date=day)
    if approve:
        clock(session.opens_at - SECOND)
        approve_tape(session.pk)
    return session


def check(day=None, **options):
    stdout = StringIO()
    call_command("check_dmr_session", *([day] if day else []), stdout=stdout, **options)
    return json.loads(stdout.getvalue())


def order(player, session, limit=None, *, side="buy", quantity=1000):
    request = OrderRequest(uuid4(), side, "limit" if limit else "market", quantity, limit)
    return submit_order(player.pk, session.date, request)[0]


@contextmanager
def worker_at(now, *args):
    # The child only ever sees the DB created and migrated by pytest-django, not the base DB.
    db = connection.settings_dict
    assert connection.vendor == "postgresql"
    assert db["NAME"] != os.environ.get("PGDATABASE", "dmr")
    local_env = {
        "PGDATABASE": db["NAME"],
        "PGHOST": db["HOST"],
        "PGPORT": db["PORT"],
        "PGUSER": db["USER"],
        "PGPASSWORD": db["PASSWORD"],
    }
    with subprocess.Popen(
        [sys.executable, "-c", WORKER, now.isoformat(), *args],
        cwd=BACKEND,
        env=os.environ | local_env | {"DJANGO_SETTINGS_MODULE": "config.settings"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    ) as worker:
        try:
            yield worker
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.wait(timeout=10)


def pass_at(now):
    with worker_at(now, "--once") as worker:
        _, error = worker.communicate(timeout=15)
        assert worker.returncode == 0, error


def wait_for_pass(worker, now):
    end = monotonic() + 15
    while monotonic() < end:
        assert worker.poll() is None, worker.stderr.read() if worker.returncode else None
        if TradingWorkerHeartbeat.objects.filter(last_success_at=now).exists():
            return
        sleep(0.05)
    pytest.fail("Worker did not record a successful pass before the rehearsal stop.")


@pytest.mark.django_db(transaction=True)
def test_session_outage_rehearsal(clock, monkeypatch):
    early = tape("2026-11-27", clock, monkeypatch)
    interrupted = tape("2026-12-01", clock, monkeypatch)
    following = tape("2026-12-02", clock, monkeypatch)
    player = User.objects.create_user("rehearsal@example.test", "Rehearsal", is_verified=True)
    liquidity = User.objects.create_user("liquidity@example.test", "Liquidity", is_verified=True)
    guest = APIClient()
    profile_url = "/api/v1/players/Rehearsal/"

    clock(early.opens_at - SECOND)
    assert check()["session"]["status"] == "scheduled"
    assert check()["worker"]["status"] == "no_heartbeat"
    clock(early.opens_at)
    order(liquidity, early, limit=10000, side="sell")
    assert order(player, early).status == Order.Status.FILLED
    clock(early.closes_at - SECOND)
    pass_at(early.closes_at - SECOND)
    assert check()["session"]["matching_lag_ticks"] == 0  # idle long, not worker backlog
    clock(early.closes_at)
    assert check()["session"]["closes_at"] == "2026-11-27T17:00:00-05:00"
    assert check()["session"]["status"] == "closed_unfinalized"
    pass_at(early.closes_at)
    assert check()["session"]["status"] == "finalized"
    assert guest.get(BOARD).json()["date"] == "2026-11-27"
    baseline = guest.get(profile_url).json()
    assert (baseline["daysPlayed"], baseline["playerTrades"]) == (1, 1)

    clock(datetime(2026, 11, 30, 8, 59, 59, tzinfo=UTC))
    assert check()["session"]["status"] == "missing_approved_tape"  # no row yet
    assert check()["session"]["phase"] == "pre_open"
    draft = tape("2026-11-30", clock, monkeypatch, approve=False)
    clock(draft.opens_at)
    pass_at(draft.opens_at)
    report = check(max_heartbeat_age=5)
    assert report["session"]["status"] == "missing_approved_tape"
    assert report["worker"]["status"] == "recent"
    assert guest.get("/api/v1/market/status/").json()["marketStatus"] == "skipped"
    with pytest.raises(TradingError, match="market_closed"):
        order(player, draft)
    pass_at(draft.closes_at)
    assert not TradingSession.objects.filter(market_session=draft).exists()

    clock(interrupted.opens_at)
    final = interrupted.ticks.get(sequence=57_599).price_cents
    entry = final - 500
    assert entry > 1
    first = order(player, interrupted, limit=entry)
    second = order(player, interrupted, limit=entry)
    pending = order(player, interrupted, limit=1)  # below the book; nothing trades with it
    first_pass = interrupted.opens_at + SECOND
    with worker_at(first_pass) as worker:
        wait_for_pass(worker, first_pass)
        assert Fill.objects.filter(account=first.account).count() == 0
        worker.terminate()
        assert worker.wait(timeout=10) < 0

    clock(interrupted.opens_at + 12 * SECOND)
    assert check()["worker"]["status"] == "observed"  # no default stale threshold
    report = check(max_heartbeat_age=5)
    assert report["worker"]["status"] == "stale"
    assert report["worker"]["age_seconds"] == 11
    assert report["session"]["matching_lag_ticks"] == 11
    assert second.account.orders.get(pk=second.pk).status == Order.Status.OPEN

    clock(interrupted.opens_at + 13 * SECOND)
    order(liquidity, interrupted, limit=entry, side="sell")
    order(liquidity, interrupted, limit=entry, side="sell")
    clock(interrupted.closes_at)
    report = check(max_heartbeat_age=5)
    assert report["session"]["date"] == "2026-12-01"  # already December 2 in UTC
    assert report["session"]["status"] == "closed_unfinalized"
    assert report["session"]["seconds_since_close"] == 0
    assert guest.get(BOARD, {"date": interrupted.date}).status_code == 404
    pass_at(interrupted.closes_at)
    pass_at(interrupted.closes_at + SECOND)
    clock(interrupted.closes_at + SECOND)
    report = check(max_heartbeat_age=5)
    assert report["worker"]["status"] == "recent"
    assert report["session"]["status"] == "finalized"
    account = first.account
    prints = list(account.fills.filter(reason=Fill.Reason.PLAYER).order_by("pk"))
    assert account.fills.count() == 3
    assert [fill.order_id for fill in prints] == [first.pk, second.pk]
    assert prints[0].tick_id is prints[1].tick_id is None
    assert account.fills.get(reason=Fill.Reason.CLOSE).tick.sequence == 57_599
    pending.refresh_from_db()
    account.refresh_from_db()
    assert pending.status == Order.Status.EXPIRED
    assert account.position_millis == account.short_proceeds_units == 0
    result = DailyResult.objects.get(account=account)
    assert (result.player_fills, result.automatic_fills, result.rank) == (2, 1, 1)
    assert account.closed_at == interrupted.closes_at
    assert (
        TradingSession.objects.get(market_session=interrupted).finalized_at == interrupted.closes_at
    )
    assert guest.get(BOARD).json()["date"] == "2026-12-01"
    assert guest.get(profile_url).json()["daysPlayed"] == 2

    clock(following.opens_at)
    client = APIClient()
    client.force_login(player)
    snapshot = client.get(f"/api/v1/trading/{following.date}/").json()
    assert (snapshot["cash"], snapshot["position"], snapshot["lockedShortProceeds"]) == (
        "10000.00000",
        "0.000",
        "0.00000",
    )
    assert snapshot["openOrders"] == snapshot["fills"] == [] and snapshot["result"] is None
    assert order(player, following, limit=1).account_id != account.pk

    TradingSession.objects.filter(market_session=interrupted).update(voided_at=timezone.now())
    assert check(interrupted.date.isoformat())["session"]["voided"] is True
    assert guest.get(BOARD, {"date": interrupted.date}).status_code == 404
    assert guest.get(BOARD).json()["date"] == "2026-11-27"
    assert guest.get(profile_url).json() == baseline


@pytest.mark.django_db
def test_check_reports_calendar_closure_without_mutating_state(clock):
    clock(datetime(2026, 11, 26, 20, tzinfo=UTC))
    assert check()["session"] == {"date": "2026-11-26", "status": "exchange_closed"}
    assert check("2029-01-02")["session"]["status"] == "calendar_unavailable"
    assert not TradingSession.objects.exists()
    assert not TradingWorkerHeartbeat.objects.exists()
