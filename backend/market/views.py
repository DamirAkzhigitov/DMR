import re
from datetime import date, datetime

from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .calendar import NEW_YORK, SECOND, CalendarUnavailable, session_hours
from .models import MarketSession, Tick

PAGE_SIZE = 2048
CURSOR = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}):([0-9]{1,5})")


def public_response(data, *, status=200):
    return Response(data, status=status, headers={"Cache-Control": "no-store"})


def snapshot(now: datetime):
    day = now.astimezone(NEW_YORK).date()
    payload = {"ticker": "DMR", "marketStatus": "closed", "simulated": True, "session": None}
    try:
        hours = session_hours(day)
    except CalendarUnavailable:
        payload["marketStatus"] = "calendar_unavailable"
        return payload, None
    if hours is None:
        return payload, None
    session = (
        MarketSession.objects.filter(
            date=day,
            opens_at=hours.opens_at,
            closes_at=hours.closes_at,
            approved_at__lte=now,
        )
        .only("date", "opens_at", "closes_at")
        .first()
    )
    if session is None:
        payload["marketStatus"] = "not_configured" if now < hours.opens_at else "skipped"
    else:
        if now < session.opens_at:
            payload["marketStatus"] = "scheduled"
        elif now < session.closes_at:
            payload["marketStatus"] = "live"
        payload["session"] = {
            "date": session.date.isoformat(),
            "opensAt": session.opens_at,
            "closesAt": session.closes_at,
        }
    return payload, session


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def status(request):
    payload, _ = snapshot(timezone.now())
    return public_response(payload)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def ticks(request):
    raw_cursor = request.query_params.get("cursor")
    cursor_day, after = None, -1
    if raw_cursor is not None:
        match = CURSOR.fullmatch(raw_cursor)
        try:
            if match is None:
                raise ValueError
            cursor_day = date.fromisoformat(match[1])
            after = int(match[2])
        except ValueError:
            return public_response({"detail": "Invalid tick cursor."}, status=400)

    now = timezone.now()
    payload, session = snapshot(now)
    payload.update(ticks=[], nextCursor=None, hasMore=False)
    if session is None or now < session.opens_at:
        return public_response(payload)

    if cursor_day != session.date:
        after = -1
    release_limit = min(now, session.closes_at - SECOND)
    released = (release_limit - session.opens_at) // SECOND
    if after > released:
        # A clock correction must not rewind a real client's cursor or re-send ticks.
        payload["nextCursor"] = raw_cursor
        return public_response(payload)
    rows = list(
        Tick.objects.filter(session=session, sequence__gt=after, sequence__lte=released)
        .order_by("sequence")
        .values_list("sequence", "price_cents")[:PAGE_SIZE]
    )
    payload["ticks"] = [{"sequence": seq, "priceCents": price} for seq, price in rows]
    last = rows[-1][0] if rows else after
    if last >= 0:
        payload["nextCursor"] = f"{session.date.isoformat()}:{last}"
    payload["hasMore"] = last < released
    return public_response(payload)
