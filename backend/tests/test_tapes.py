from datetime import UTC, date, datetime
from io import StringIO

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.urls import reverse
from market.calendar import SECOND, CalendarUnavailable, session_hours
from market.models import MarketSession, Tick
from market.tapes import TapeError, approve_tape, generate_tape, synthetic_prices


@pytest.mark.parametrize(
    ("day", "open_utc", "close_utc", "count"),
    [
        ("2026-03-06", "2026-03-06T09:00", "2026-03-07T01:00", 57_600),
        ("2026-03-09", "2026-03-09T08:00", "2026-03-10T00:00", 57_600),
        ("2026-10-30", "2026-10-30T08:00", "2026-10-31T00:00", 57_600),
        ("2026-11-02", "2026-11-02T09:00", "2026-11-03T01:00", 57_600),
        ("2026-11-27", "2026-11-27T09:00", "2026-11-27T22:00", 46_800),
        ("2028-07-03", "2028-07-03T08:00", "2028-07-03T21:00", 46_800),
    ],
)
def test_reviewed_hours(day, open_utc, close_utc, count):
    hours = session_hours(date.fromisoformat(day))
    assert hours.opens_at == datetime.fromisoformat(open_utc).replace(tzinfo=UTC)
    assert hours.closes_at == datetime.fromisoformat(close_utc).replace(tzinfo=UTC)
    assert hours.tick_count == count


@pytest.mark.parametrize("day", ["2026-07-03", "2026-11-26", "2026-11-28", "2027-12-24"])
def test_holiday_or_weekend(day):
    assert session_hours(date.fromisoformat(day)) is None


def test_no_inferred_calendar():
    with pytest.raises(CalendarUnavailable):
        session_hours(date(2029, 1, 2))
    with pytest.raises(CommandError, match="No reviewed"):
        call_command("generate_dmr_tape", "2029-01-02")


def test_seeded_generator_is_stable():
    seed = "14" * 32
    prices = list(synthetic_prices(seed, 600))
    assert len(set(prices)) > 1 and min(prices) > 0
    assert prices == list(synthetic_prices(seed, 600))
    assert prices != list(synthetic_prices("15" * 32, 600))


@pytest.mark.django_db
def test_generate_preview_approve_and_protect_tape(client, django_user_model, monkeypatch):
    output = StringIO()
    call_command("generate_dmr_tape", "2028-07-02", "--through", "2028-07-03", stdout=output)
    assert "exchange closed" in output.getvalue()
    draft = MarketSession.objects.get(date=date(2028, 7, 3))
    assert draft.approved_at is None
    assert draft.ticks.count() == 46_800
    assert not generate_tape(draft.date)

    # Freeze the server clock, not the admin, generator or database logic.
    monkeypatch.setattr("market.tapes.timezone.now", lambda: draft.opens_at - SECOND)
    staff = django_user_model.objects.create(
        email="operator@example.test", handle="ops", is_staff=True
    )
    staff.user_permissions.add(Permission.objects.get(codename="view_marketsession"))
    client.force_login(staff)
    listing = reverse("admin:market_marketsession_changelist")
    preview = client.get(reverse("admin:market_marketsession_change", args=[draft.pk]))
    assert preview.status_code == 200 and "46,800 ticks" in preview.content.decode()
    assert draft.seed not in preview.content.decode()
    selection = {"action": "approve", "_selected_action": draft.pk, "index": "0"}
    client.post(listing, selection)
    draft.refresh_from_db()
    assert draft.approved_at is None

    staff.user_permissions.add(Permission.objects.get(codename="approve_marketsession"))
    assert client.post(listing, selection, follow=True).status_code == 200
    draft.refresh_from_db()
    assert draft.approved_at == draft.opens_at - SECOND
    assert not generate_tape(draft.date)
    with pytest.raises(TapeError, match="already approved"):
        approve_tape(draft.pk)
    for mutation in (
        lambda: draft.ticks.update(price_cents=10),
        lambda: draft.ticks.filter(sequence=0).delete(),
        lambda: Tick.objects.create(session=draft, sequence=46_800, price_cents=10),
        lambda: MarketSession.objects.filter(pk=draft.pk).update(approved_at=None),
        draft.delete,
    ):
        with pytest.raises(IntegrityError, match="immutable"), transaction.atomic():
            mutation()


@pytest.mark.django_db
def test_rejects_damaged_or_late_tape(monkeypatch):
    day = date(2026, 12, 24)
    generate_tape(day)
    draft = MarketSession.objects.get(date=day)
    monkeypatch.setattr("market.tapes.timezone.now", lambda: draft.opens_at - SECOND)
    Tick.objects.filter(session=draft, sequence=2).update(price_cents=1)
    with pytest.raises(TapeError, match="checksum"):
        approve_tape(draft.pk)
    Tick.objects.filter(session=draft, sequence=2).delete()
    with pytest.raises(TapeError, match="consecutive"):
        approve_tape(draft.pk)
    monkeypatch.setattr("market.tapes.timezone.now", lambda: draft.opens_at)
    with pytest.raises(TapeError, match="deadline"):
        approve_tape(draft.pk)
    draft.refresh_from_db()
    assert draft.approved_at is None
