from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from accounts.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection, connections
from market.models import MarketSession, Tick
from rest_framework.test import APIClient
from trading.engine import OrderRequest, TradingError, cancel_order, run_pass, submit_order
from trading.models import STARTING_UNITS, DailyAccount, DailyResult, Fill, Order, TradingSession

OPEN = datetime(2026, 12, 7, 9, tzinfo=UTC)
SECOND = timedelta(seconds=1)


def make_tape(prices, opens=OPEN, approved=True):
    tape = MarketSession.objects.create(
        date=opens.date(),
        opens_at=opens,
        closes_at=opens + len(prices) * SECOND,
        seed="0" * 64,
        generator_version="test",
        checksum="0" * 64,
    )
    Tick.objects.bulk_create(
        Tick(session=tape, sequence=sequence, price_cents=price)
        for sequence, price in enumerate(prices)
    )
    if approved:
        MarketSession.objects.filter(pk=tape.pk).update(approved_at=opens - SECOND)
    return tape


def make_player(handle="trader", verified=True):
    return User.objects.create_user(f"{handle}@example.test", handle, is_verified=verified)


@pytest.fixture
def clock(monkeypatch):
    now = OPEN
    monkeypatch.setattr("trading.engine.timezone.now", lambda: now)

    def set_time(when):
        nonlocal now
        now = when

    return set_time


def place(player, tape, side="buy", quantity=1000, limit=None):
    request = OrderRequest(uuid4(), side, "market" if limit is None else "limit", quantity, limit)
    return submit_order(player.pk, tape.date, request)[0]


@pytest.mark.django_db(transaction=True)
def test_fractional_market_limit_close_and_next_day_reset(clock):
    tape = make_tape([10001, 11003])
    player = make_player()
    # Immediately marketable: execute at the current tick, not the submitted limit.
    order = place(player, tape, quantity=1001, limit=10500)
    assert order.status == Order.Status.FILLED
    assert order.fill.price_cents == 10001 and order.fill.tick.sequence == 0
    assert order.fill.quantity_millis == 1001 and order.fill.fee_units == 100_000
    account = DailyAccount.objects.get(player=player)
    assert account.cash_units == STARTING_UNITS - 1001 * 10001 - 100_000
    pending = place(player, tape, limit=9500)

    clock(tape.closes_at)
    call_command("run_dmr_trading", once=True)
    call_command("run_dmr_trading", once=True)
    pending.refresh_from_db()
    account.refresh_from_db()
    assert pending.status == Order.Status.EXPIRED
    assert account.position_millis == account.short_proceeds_units == 0
    exit_fill = account.fills.get(reason=Fill.Reason.CLOSE)
    assert (exit_fill.tick.sequence, exit_fill.price_cents, exit_fill.executed_at) == (
        1,
        11003,
        tape.closes_at,
    )
    assert account.result.pnl_units == 1001 * (11003 - 10001) - 200_000
    assert (account.result.player_fills, account.result.automatic_fills, account.result.rank) == (
        1,
        1,
        1,
    )
    assert account.fills.count() == 2
    assert TradingSession.objects.get(market_session=tape).finalized_at == tape.closes_at

    next_tape = make_tape([11003], opens=OPEN + timedelta(days=1))
    clock(next_tape.opens_at)
    next_order = place(player, next_tape, limit=9000)
    assert (
        next_order.account.cash_units,
        next_order.account.position_millis,
        next_order.account.short_proceeds_units,
    ) == (
        STARTING_UNITS,
        0,
        0,
    )
    assert next_order.account_id != account.pk
    assert next_order.account.orders.count() == 1


@pytest.mark.django_db
def test_late_cancellation_uses_first_eligible_tick_and_worker_resumes(clock):
    tape = make_tape([10000, 9700, 9600, 12000, 7000])
    player = make_player()
    late_buy = place(player, tape, limit=9800)
    early_cancel = place(player, tape, limit=9800)
    sell = place(player, tape, side="sell", limit=11500)
    assert cancel_order(player.pk, tape.date, early_cancel.pk).status == Order.Status.CANCELED
    run_pass(OPEN)  # No future tick may execute an order.
    assert not Fill.objects.exists()
    clock(OPEN + 2 * SECOND)
    assert cancel_order(player.pk, tape.date, late_buy.pk).status == Order.Status.FILLED
    buy_fill = Fill.objects.get(order=late_buy)
    assert (buy_fill.price_cents, buy_fill.tick.sequence, buy_fill.executed_at) == (
        9700,
        1,
        OPEN + SECOND,
    )
    assert DailyAccount.objects.get(player=player).processed_sequence == 2
    run_pass(OPEN + 4 * SECOND)
    run_pass(OPEN + 4 * SECOND)
    sell_fill = Fill.objects.get(order=sell)
    assert (sell_fill.price_cents, sell_fill.tick.sequence) == (12000, 3)
    assert Fill.objects.count() == 2
    assert not Fill.objects.filter(order=early_cancel).exists()


@pytest.mark.django_db
def test_short_proceeds_reserved_margin_threshold_and_gap_loss(clock):
    tape = make_tape([10000, 14999, 15000, 50000, 9000])
    player = make_player()
    # 50 shares at 100: sale proceeds are segregated and cannot fund another entry.
    short = place(player, tape, side="sell", quantity=50_000)
    account = short.account
    assert account.short_proceeds_units == 500_000_000
    assert account.cash_units == 999_900_000
    assert place(player, tape, side="sell", quantity=50_000).status == Order.Status.REJECTED
    pending = place(player, tape, limit=8000)
    assert pending.status == Order.Status.OPEN
    # Skip from release 0 to release 4. The worker must close at release 2 even though
    # release 4 would put the account back above margin.
    run_pass(OPEN + 4 * SECOND)
    account.refresh_from_db()
    assert account.position_millis == account.short_proceeds_units == 0
    margin_fill = account.fills.get(reason=Fill.Reason.MARGIN)
    assert (margin_fill.tick.sequence, margin_fill.price_cents) == (2, 15000)
    pending.refresh_from_db()
    assert pending.status == Order.Status.CANCELED

    gap = make_tape([10000, 50000, 9000], opens=OPEN + timedelta(days=1))
    clock(gap.opens_at)
    place(player, gap, side="sell", quantity=50_000)
    run_pass(gap.closes_at)
    result = DailyResult.objects.get(account__session__market_session=gap)
    assert result.pnl_units == -2_000_200_000
    assert result.account.cash_units == -1_000_200_000
    assert (result.player_fills, result.automatic_fills) == (1, 1)
    assert result.account.fills.get(reason=Fill.Reason.MARGIN).tick.sequence == 1


@pytest.mark.django_db
def test_exact_margin_threshold_and_partial_cover(clock):
    tape = make_tape([10000, 14999, 15000, 13000])
    player = make_player()
    short = place(player, tape, side="sell", quantity=50_000)
    run_pass(OPEN + SECOND)
    assert Fill.objects.count() == 1  # equity equals liability exactly at 149.99
    clock(OPEN + SECOND)
    cover = place(player, tape, quantity=25_001)
    assert cover.status == Order.Status.FILLED
    account = short.account
    account.refresh_from_db()
    assert (account.position_millis, account.short_proceeds_units) == (-24_999, 249_990_000)
    run_pass(tape.closes_at)
    assert account.fills.get(reason=Fill.Reason.CLOSE).quantity_millis == 24_999
    assert not account.fills.filter(reason=Fill.Reason.MARGIN).exists()


@pytest.mark.django_db
def test_collateral_reservation_and_fill_price_risk_check(clock):
    tape = make_tape([10000, 50000])
    player = make_player()
    buy = place(player, tape, quantity=99_000, limit=9999)
    assert buy.status == Order.Status.OPEN
    assert place(player, tape, quantity=2000).status == Order.Status.REJECTED
    cancel_order(player.pk, tape.date, buy.pk)
    assert buy.account.fills.count() == 0
    sell = place(player, tape, side="sell", quantity=90_000, limit=10100)
    assert sell.status == Order.Status.OPEN
    run_pass(tape.closes_at)
    sell.refresh_from_db()
    assert sell.status == Order.Status.REJECTED
    assert sell.account.fills.count() == 0
    assert sell.account.result.rank is None
    assert sell.account.result.pnl_units == 0


@pytest.mark.django_db
def test_session_bounds_eligibility_and_idempotent_retries(clock):
    tape = make_tape([10000, 9900])
    draft = make_tape([10000], opens=OPEN + timedelta(days=1), approved=False)
    player = make_player()
    outsider = make_player("outsider", verified=False)
    request = OrderRequest(uuid4(), "buy", "market", 1)
    clock(OPEN - timedelta(microseconds=1))
    with pytest.raises(TradingError, match="market_closed"):
        submit_order(player.pk, tape.date, request)
    clock(OPEN)
    with pytest.raises(TradingError, match="not_eligible"):
        submit_order(outsider.pk, tape.date, request)
    order, created = submit_order(player.pk, tape.date, request)
    assert created
    assert submit_order(player.pk, tape.date, request) == (order, False)
    with pytest.raises(TradingError, match="request_conflict"):
        submit_order(player.pk, tape.date, replace(request, quantity_millis=2))
    clock(tape.closes_at)
    with pytest.raises(TradingError, match="market_closed"):
        place(player, tape)
    assert submit_order(player.pk, tape.date, request) == (order, False)
    clock(draft.opens_at)
    with pytest.raises(TradingError, match="market_closed"):
        place(player, draft)
    assert Order.objects.count() == Fill.objects.count() == 1


@pytest.mark.django_db
def test_exact_competition_ranks_exclude_no_fills(clock):
    tape = make_tape([10000, 11000])
    for handle, quantity in [("one", 10000), ("two", 10000), ("three", 1000)]:
        place(make_player(handle), tape, quantity=quantity)
    place(make_player("unfilled"), tape, limit=8000)
    assert not DailyResult.objects.exists()
    run_pass(tape.closes_at)
    assert list(DailyResult.objects.order_by("-pnl_units").values_list("rank", flat=True)) == [
        1,
        1,
        3,
        None,
    ]
    response = APIClient().get("/api/v1/leaderboard/", {"date": tape.date.isoformat()})
    assert response.status_code == 200
    assert [(row["rank"], row["handle"], row["netPnl"]) for row in response.json()["entries"]] == [
        (1, "one", "98.00000"),
        (1, "two", "98.00000"),
        (3, "three", "8.00000"),
    ]


def race(*operations):
    start = Barrier(len(operations), timeout=5)

    def job(operation):
        try:
            start.wait()
            return operation()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=len(operations)) as executor:
        jobs = [executor.submit(job, operation) for operation in operations]
        return [future.result(timeout=10) for future in jobs]


@pytest.mark.django_db(transaction=True)
def test_concurrent_submission_and_settlement(clock):
    assert connection.vendor == "postgresql"
    tape = make_tape([10000, 10100])
    player = make_player()
    a = OrderRequest(uuid4(), "buy", "market", 75_000)
    b = replace(a, request_id=uuid4())
    # Two retries for one order race each other and a different order that cannot also fill.
    outcomes = race(*(lambda req=req: submit_order(player.pk, tape.date, req) for req in (a, a, b)))
    assert sorted(created for _, created in outcomes) == [False, True, True]
    assert outcomes[0][0].pk == outcomes[1][0].pk
    assert Order.objects.filter(status=Order.Status.FILLED).count() == 1
    assert Order.objects.filter(status=Order.Status.REJECTED).count() == 1
    assert DailyAccount.objects.get().position_millis == 75_000
    race(lambda: run_pass(tape.closes_at), lambda: run_pass(tape.closes_at))
    assert Fill.objects.count() == 2
    assert DailyResult.objects.get().pnl_units == 75_000 * 100 - 200_000


@pytest.mark.django_db(transaction=True)
def test_concurrent_matching_and_cancel_cannot_undo_earlier_fill(clock):
    tape = make_tape([10000, 9900, 10100])
    player = make_player()
    order = place(player, tape, limit=9900)
    clock(OPEN + 2 * SECOND)
    _, result = race(
        lambda: run_pass(OPEN + 2 * SECOND),
        lambda: cancel_order(player.pk, tape.date, order.pk),
    )
    assert result.status == Order.Status.FILLED
    assert Fill.objects.get().tick.sequence == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity_millis": 0},
        {"quantity_millis": 1.2},
        {"quantity_millis": 2**63},
        {"side": "unknown"},
        {"kind": "limit"},
        {"kind": "limit", "limit_price_cents": 0},
        {"limit_price_cents": 1000},
    ],
)
def test_order_request_rejects_invalid_fixed_point_inputs(changes):
    valid = OrderRequest(uuid4(), "buy", "market", 1)
    with pytest.raises(TradingError, match="invalid_order"):
        replace(valid, **changes)


@pytest.mark.django_db
def test_last_tick_matches_before_session_close(clock):
    tape = make_tape([10000, 9000])
    order = place(make_player(), tape, limit=9500)
    run_pass(tape.closes_at)
    assert list(order.account.fills.order_by("pk").values_list("reason", "tick__sequence")) == [
        (Fill.Reason.PLAYER, 1),
        (Fill.Reason.CLOSE, 1),
    ]
    assert order.account.result.pnl_units == -200_000


@pytest.fixture
def trading_clients():
    cache.clear()

    def make_client(player=None):
        client = APIClient(enforce_csrf_checks=True)
        if player:
            client.force_login(player)
        token = client.get("/api/v1/account/session/").json()["csrfToken"]
        return client, {"HTTP_X_CSRFTOKEN": token}

    return make_client


@pytest.mark.django_db
def test_trading_api_privacy_csrf_and_retry(clock, trading_clients):
    tape = make_tape([10000, 9500, 9100])
    path = f"/api/v1/trading/{tape.date}/"
    order_data = {
        "requestId": str(uuid4()),
        "side": "buy",
        "kind": "limit",
        "quantity": "2.001",
        "limitPrice": "97.01",
    }
    for player in (None, make_player("unverified", verified=False)):
        client, csrf = trading_clients(player)
        assert client.get(path).status_code == 403
        assert client.get(f"{path}fills/").status_code == 403
        assert client.post(f"{path}orders/", order_data, format="json", **csrf).status_code == 403

    first, csrf = trading_clients(make_player("verified"))
    second, other_csrf = trading_clients(make_player("other"))
    response = first.get(path)
    assert "no-store" in response.headers["Cache-Control"]
    assert response.json()["cash"] == "10000.00000"
    assert not DailyAccount.objects.exists()
    assert first.post(f"{path}orders/", order_data, format="json").status_code == 403
    submitted = first.post(f"{path}orders/", order_data, format="json", **csrf)
    assert submitted.status_code == 201
    order = submitted.json()
    assert order == {
        "id": order["id"],
        "side": "buy",
        "kind": "limit",
        "status": "open",
        "quantity": "2.001",
        "limitPriceCents": 9701,
    }
    assert first.get(path).json()["openOrders"] == [order]
    assert second.get(path).json()["openOrders"] == []
    cancel = f"{path}orders/{order['id']}/cancel/"
    assert second.post(cancel, **other_csrf).status_code == 404
    assert first.post(cancel).status_code == 403
    assert (
        first.post(
            f"{path}orders/", {**order_data, "quantity": "1"}, format="json", **csrf
        ).status_code
        == 409
    )

    clock(OPEN + SECOND)
    run_pass(OPEN + SECOND)
    retry = first.post(f"{path}orders/", order_data, format="json", **csrf)
    assert retry.status_code == 200 and retry.json()["status"] == "filled"
    assert first.post(cancel, **csrf).json()["status"] == "filled"
    assert Order.objects.count() == Fill.objects.count() == 1
    snapshot = first.get(path).json()
    assert snapshot["cash"] == "9808.90500" and snapshot["position"] == "2.001"
    assert snapshot["fills"][0]["priceCents"] == 9500
    assert snapshot["fills"][0]["fee"] == "1.00000"
    assert second.get(f"{path}fills/").json() == {"fills": [], "nextBefore": None}

    clock(tape.closes_at)
    assert first.get(path).json()["settling"] is True
    run_pass(tape.closes_at)
    closed = first.get(path).json()
    assert closed["result"] == {"pnl": "-10.00400", "playerFills": 1, "automaticFills": 1}
    assert closed["position"] == "0.000" and closed["settling"] is False
    assert second.get(path).json()["result"] is None


@pytest.mark.django_db
def test_trading_api_validation_and_fill_pagination(clock, trading_clients, monkeypatch):
    monkeypatch.setattr("trading.views.FILL_PAGE_SIZE", 2)
    tape = make_tape([10000, 9900])
    path = f"/api/v1/trading/{tape.date}/"
    first, csrf = trading_clients(make_player("verified"))
    order_data = {"requestId": str(uuid4()), "side": "buy", "kind": "market", "quantity": "1.001"}
    for changes in (
        {"quantity": "0.0001"},
        {"quantity": 1.001},
        {"quantity": "1e-3"},
        {"kind": "limit"},
        {"limitPrice": "100.01"},
        {"quantity": "9223372036854775.808"},
    ):
        assert (
            first.post(
                f"{path}orders/", {**order_data, **changes}, format="json", **csrf
            ).status_code
            == 400
        )
    assert not Order.objects.exists()
    assert first.get("/api/v1/trading/2026-02-30/").status_code == 400
    assert first.get(f"{path}fills/?before=-1").status_code == 400
    for _ in range(3):
        assert (
            first.post(
                f"{path}orders/", {**order_data, "requestId": str(uuid4())}, format="json", **csrf
            ).status_code
            == 201
        )
    snapshot = first.get(path).json()
    assert len(snapshot["fills"]) == 2 and snapshot["nextBefore"] == snapshot["fills"][-1]["id"]
    older = first.get(f"{path}fills/?before={snapshot['nextBefore']}").json()
    assert len(older["fills"]) == 1 and older["nextBefore"] is None
    assert int(older["fills"][0]["id"]) < int(snapshot["nextBefore"])
