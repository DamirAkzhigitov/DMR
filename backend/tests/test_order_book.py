from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from accounts.models import User
from market.models import MarketSession, Tick
from trading.accounting import Balance
from trading.engine import OrderRequest, cancel_order, submit_order
from trading.models import FEE_UNITS, STARTING_UNITS, DailyAccount, Fill, Order, TradingSession

OPEN = datetime(2026, 12, 7, 9, tzinfo=UTC)
SECOND = timedelta(seconds=1)

pytestmark = pytest.mark.django_db(transaction=True)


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


def last_trade_price(tape):
    return TradingSession.objects.get(market_session=tape).last_trade_price_cents


def assert_player_fill(order, price, quantity):
    fill = Fill.objects.get(order=order)
    assert fill.tick is None
    assert fill.reason == Fill.Reason.PLAYER
    assert fill.fee_units == FEE_UNITS
    assert (fill.side, fill.price_cents, fill.quantity_millis) == (order.side, price, quantity)


def test_uncrossed_limit_rests_without_fill_or_last_price(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=200)
    buy = place(buyer, tape, side="buy", quantity=1000, limit=100)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.OPEN
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_market_buy_fills_at_resting_sell_price(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    buy = place(buyer, tape, quantity=1000)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.FILLED
    assert_player_fill(sell, 100, 1000)
    assert_player_fill(buy, 100, 1000)
    assert last_trade_price(tape) == 100


def test_lower_price_trades_first_with_a_print_at_each_maker_price(clock):
    tape = make_tape([10000] * 8)
    early = make_player("early")
    later = make_player("later")
    buyer = make_player("buyer")
    high = place(early, tape, side="sell", quantity=1000, limit=150)
    clock(OPEN + SECOND)
    low = place(later, tape, side="sell", quantity=1000, limit=100)
    clock(OPEN + 2 * SECOND)
    buy = place(buyer, tape, quantity=2000)
    for order in (high, low, buy):
        order.refresh_from_db()
        assert order.status == Order.Status.FILLED
    assert_player_fill(low, 100, 1000)
    assert_player_fill(high, 150, 1000)
    prints = list(
        Fill.objects.filter(order=buy).order_by("pk").values_list("price_cents", "quantity_millis")
    )
    assert prints == [
        (100, 1000),
        (150, 1000),
    ]
    assert {
        (fill.tick, fill.reason, fill.fee_units) for fill in Fill.objects.filter(order=buy)
    } == {(None, Fill.Reason.PLAYER, FEE_UNITS)}
    assert last_trade_price(tape) == 150


def test_market_buy_rejected_when_no_resting_sell(clock):
    tape = make_tape([10000])
    buyer = make_player("buyer")
    buy = place(buyer, tape, quantity=1000)
    assert buy.status == Order.Status.REJECTED
    assert not Fill.objects.filter(order=buy).exists()
    assert last_trade_price(tape) is None


def test_market_buy_rejected_when_resting_size_is_smaller(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    buy = place(buyer, tape, quantity=5000)
    sell.refresh_from_db()
    assert buy.status == Order.Status.REJECTED
    assert sell.status == Order.Status.OPEN
    assert not Fill.objects.filter(order=buy).exists()
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_buy_limit_rests_when_it_cannot_be_fully_filled(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    buy = place(buyer, tape, side="buy", quantity=5000, limit=100)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.OPEN
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_buy_limit_above_the_market_fills_at_maker_price(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    buy = place(buyer, tape, side="buy", quantity=1000, limit=150)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.FILLED
    assert_player_fill(sell, 100, 1000)
    assert_player_fill(buy, 100, 1000)
    assert last_trade_price(tape) == 100


def test_same_player_buy_limit_does_not_self_match(clock):
    tape = make_tape([10000])
    player = make_player("solo")
    sell = place(player, tape, side="sell", quantity=1000, limit=100)
    buy = place(player, tape, side="buy", quantity=1000, limit=100)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.OPEN
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_same_player_market_buy_does_not_self_match(clock):
    tape = make_tape([10000])
    player = make_player("solo")
    sell = place(player, tape, side="sell", quantity=1000, limit=100)
    buy = place(player, tape, quantity=1000)
    sell.refresh_from_db()
    assert sell.status == Order.Status.OPEN
    assert buy.status == Order.Status.REJECTED
    assert not Fill.objects.filter(order=buy).exists()
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_canceled_sell_leaves_market_buy_rejected(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    assert cancel_order(seller.pk, tape.date, sell.pk).status == Order.Status.CANCELED
    buy = place(buyer, tape, quantity=1000)
    assert buy.status == Order.Status.REJECTED
    assert not Fill.objects.exists()
    assert last_trade_price(tape) is None


def test_cancel_filled_order_does_not_reverse_the_fill(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    sell = place(seller, tape, side="sell", quantity=1000, limit=100)
    place(buyer, tape, side="buy", quantity=1000, limit=100)
    sell.refresh_from_db()
    assert sell.status == Order.Status.FILLED
    account = DailyAccount.objects.get(player=seller)
    cash = account.cash_units
    position = account.position_millis
    fills = Fill.objects.count()
    returned = cancel_order(seller.pk, tape.date, sell.pk)
    sell.refresh_from_db()
    account.refresh_from_db()
    assert returned.pk == sell.pk
    assert returned.status == sell.status == Order.Status.FILLED
    assert account.cash_units == cash
    assert account.position_millis == position
    assert Fill.objects.count() == fills
    assert_player_fill(sell, 100, 1000)


def test_duplicate_request_id_does_not_create_a_second_order(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    request = OrderRequest(uuid4(), "sell", "limit", 1000, 100)
    first, created = submit_order(seller.pk, tape.date, request)
    second, created_again = submit_order(seller.pk, tape.date, request)
    assert created
    assert not created_again
    assert first.pk == second.pk
    assert Order.objects.count() == 1


def test_equal_price_earlier_sell_fills_before_later_sell(clock):
    tape = make_tape([10000] * 8)
    seller_a = make_player("seller_a")
    seller_b = make_player("seller_b")
    buyer = make_player("buyer")
    early = place(seller_a, tape, side="sell", quantity=1000, limit=100)
    clock(OPEN + SECOND)
    later = place(seller_b, tape, side="sell", quantity=1000, limit=100)
    clock(OPEN + 2 * SECOND)
    buy = place(buyer, tape, side="buy", quantity=1000, limit=100)
    early.refresh_from_db()
    later.refresh_from_db()
    buy.refresh_from_db()
    assert early.status == buy.status == Order.Status.FILLED
    assert later.status == Order.Status.OPEN
    assert_player_fill(early, 100, 1000)
    assert_player_fill(buy, 100, 1000)
    assert not Fill.objects.filter(order=later).exists()
    assert last_trade_price(tape) == 100


def test_trade_updates_cash_and_position_from_quote(clock):
    tape = make_tape([10000])
    seller = make_player("seller")
    buyer = make_player("buyer")
    quantity = 1000
    price = 100
    sell = place(seller, tape, side="sell", quantity=quantity, limit=price)
    buy = place(buyer, tape, side="buy", quantity=quantity, limit=price)
    sell.refresh_from_db()
    buy.refresh_from_db()
    assert sell.status == buy.status == Order.Status.FILLED
    seller_balance, _, _ = Balance(STARTING_UNITS, 0, 0).quote(Order.Side.SELL, quantity, price)
    buyer_balance, _, _ = Balance(STARTING_UNITS, 0, 0).quote(Order.Side.BUY, quantity, price)
    seller_account = DailyAccount.objects.get(player=seller)
    buyer_account = DailyAccount.objects.get(player=buyer)
    assert (
        int(seller_account.cash_units),
        int(seller_account.short_proceeds_units),
        seller_account.position_millis,
    ) == (
        seller_balance.cash,
        seller_balance.locked,
        seller_balance.position,
    )
    assert (
        int(buyer_account.cash_units),
        int(buyer_account.short_proceeds_units),
        buyer_account.position_millis,
    ) == (
        buyer_balance.cash,
        buyer_balance.locked,
        buyer_balance.position,
    )
    assert_player_fill(sell, price, quantity)
    assert_player_fill(buy, price, quantity)
