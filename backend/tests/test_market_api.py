from datetime import UTC, date, datetime, timedelta

import pytest
from market.calendar import SECOND
from market.models import MarketSession
from market.tapes import approve_tape, generate_tape
from market.views import PAGE_SIZE

STATUS = "/api/v1/market/status/"
TICKS = "/api/v1/market/ticks/"


@pytest.mark.django_db
def test_guest_replay_releases_only_elapsed_ticks_and_reconnects(client, monkeypatch):
    day = date(2026, 11, 27)
    generate_tape(day)
    draft = MarketSession.objects.get(date=day)
    now = draft.opens_at - SECOND
    monkeypatch.setattr("market.views.timezone.now", lambda: now)

    payload = client.get(STATUS).json()
    assert payload == {
        "ticker": "DMR",
        "marketStatus": "not_configured",
        "simulated": True,
        "session": None,
    }
    assert client.get(TICKS).json()["ticks"] == []
    now = draft.opens_at
    skipped = client.get(TICKS).json()
    assert skipped["marketStatus"] == "skipped" and skipped["ticks"] == []
    now = draft.opens_at - SECOND
    approve_tape(draft.pk)
    now = draft.opens_at - timedelta(microseconds=1)
    scheduled = client.get(TICKS).json()
    assert scheduled["marketStatus"] == "scheduled" and scheduled["ticks"] == []
    assert set(scheduled["session"]) == {"date", "opensAt", "closesAt"}

    now = draft.opens_at
    first = client.get(TICKS)
    assert first.headers["Cache-Control"] == "no-store"
    page = first.json()
    assert page["marketStatus"] == "live"
    assert page["ticks"] == [{"sequence": 0, "priceCents": 10_000}]
    cursor = page["nextCursor"]
    assert cursor == "2026-11-27:0"
    assert set(page) == {
        "ticker",
        "marketStatus",
        "simulated",
        "session",
        "ticks",
        "nextCursor",
        "hasMore",
    }
    now = draft.opens_at + timedelta(microseconds=999_999)
    assert client.get(TICKS, {"cursor": cursor}).json()["ticks"] == []
    now = draft.opens_at + SECOND
    assert [tick["sequence"] for tick in client.get(TICKS, {"cursor": cursor}).json()["ticks"]] == [
        1
    ]
    assert client.get(TICKS, {"cursor": "2026-11-27:46797"}).json()["ticks"] == []

    now = draft.opens_at + (PAGE_SIZE + 5) * SECOND
    expected = list(range(1, PAGE_SIZE + 6))
    received = []
    for _ in range(2):
        page = client.get(TICKS, {"cursor": cursor}).json()
        received.extend(tick["sequence"] for tick in page["ticks"])
        cursor = page["nextCursor"]
    assert received == expected and not page["hasMore"]
    assert cursor == f"2026-11-27:{PAGE_SIZE + 5}"

    now = draft.closes_at - SECOND
    tail = client.get(TICKS, {"cursor": "2026-11-27:46797"}).json()
    assert [tick["sequence"] for tick in tail["ticks"]] == [46_798, 46_799]
    now = draft.closes_at
    assert (ended := client.get(TICKS, {"cursor": tail["nextCursor"]}).json())["ticks"] == []
    assert ended["marketStatus"] == "closed"
    now = datetime(2026, 11, 28, 4, 59, tzinfo=UTC)
    assert client.get(STATUS).json()["session"]["date"] == str(day)
    now += timedelta(minutes=1)
    assert client.get(TICKS, {"cursor": tail["nextCursor"]}).json()["session"] is None

    for broken in ("", "2026-02-30:0", "2026-11-27:-1", "2026-11-27:123456789"):
        assert client.get(TICKS, {"cursor": broken}).status_code == 400
    assert client.post(TICKS).status_code == 405


@pytest.mark.django_db
def test_stale_cursor_restarts_new_exchange_day(client, monkeypatch):
    day = date(2026, 11, 30)
    generate_tape(day)
    draft = MarketSession.objects.get(date=day)
    assert draft.ticks.count() == 57_600
    now = draft.opens_at - SECOND
    monkeypatch.setattr("market.views.timezone.now", lambda: now)
    approve_tape(draft.pk)
    now = draft.opens_at + 2 * SECOND
    page = client.get(TICKS, {"cursor": "2026-11-27:46799"}).json()
    assert [tick["sequence"] for tick in page["ticks"]] == [0, 1, 2]
    assert page["nextCursor"] == "2026-11-30:2"
    assert not page["hasMore"]
