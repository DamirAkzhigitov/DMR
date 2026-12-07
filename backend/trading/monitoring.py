from datetime import date, datetime

from django.db.models import Exists, Min, OuterRef, Q
from django.utils import timezone
from market.calendar import NEW_YORK, CalendarUnavailable, session_hours
from market.models import MarketSession

from .engine import released_sequence
from .models import DailyAccount, Order, TradingWorkerHeartbeat

WORKER_ID = 1


def record_worker_success(at: datetime):
    TradingWorkerHeartbeat.objects.bulk_create(
        [TradingWorkerHeartbeat(pk=WORKER_ID, last_success_at=at)],
        update_conflicts=True,
        update_fields=("last_success_at",),
        unique_fields=("pk",),
    )


def session_check(now: datetime, day: date | None = None) -> dict:
    day = day or now.astimezone(NEW_YORK).date()
    report = {"date": day.isoformat()}
    try:
        hours = session_hours(day)
    except CalendarUnavailable:
        return report | {"status": "calendar_unavailable"}
    if hours is None:
        return report | {"status": "exchange_closed"}

    phase = "pre_open" if now < hours.opens_at else "live" if now < hours.closes_at else "closed"
    report.update(
        phase=phase,
        opens_at=hours.opens_at.astimezone(NEW_YORK).isoformat(),
        closes_at=hours.closes_at.astimezone(NEW_YORK).isoformat(),
    )
    tape = (
        MarketSession.objects.filter(
            date=day, opens_at=hours.opens_at, closes_at=hours.closes_at, approved_at__lte=now
        )
        .select_related("trading")
        .defer("seed", "generator_version", "checksum")
        .first()
    )
    if tape is None:
        return report | {"status": "missing_approved_tape"}

    trading = getattr(tape, "trading", None)
    report["voided"] = bool(trading and trading.voided_at)
    if trading and trading.finalized_at:
        return report | {"status": "finalized"}
    if phase == "closed":
        return report | {
            "status": "closed_unfinalized",
            "seconds_since_close": (now - hours.closes_at).total_seconds(),
        }
    if phase == "pre_open":
        return report | {"status": "scheduled"}

    # The worker intentionally ignores idle long/flat accounts; their checkpoints are not lag.
    oldest_sequence = None
    if trading is not None:
        open_orders = Order.objects.filter(account=OuterRef("pk"), status=Order.Status.OPEN)
        oldest_sequence = (
            DailyAccount.objects.filter(session=trading, closed_at__isnull=True)
            .filter(Q(position_millis__lt=0) | Exists(open_orders))
            .aggregate(oldest=Min("processed_sequence"))["oldest"]
        )
    lag = 0 if oldest_sequence is None else max(0, released_sequence(tape, now) - oldest_sequence)
    return report | {"status": "live", "matching_lag_ticks": lag}


def worker_check(max_age_seconds: int | None = None) -> dict:
    at = (
        TradingWorkerHeartbeat.objects.filter(pk=WORKER_ID)
        .values_list("last_success_at", flat=True)
        .first()
    )
    if at is None:
        return {"status": "no_heartbeat"}
    age = (timezone.now() - at).total_seconds()
    if age < 0:
        status = "clock_skew"
    elif max_age_seconds is None:
        status = "observed"
    else:
        status = "stale" if age > max_age_seconds else "recent"
    return {"status": status, "last_success_at": at.isoformat(), "age_seconds": age}
