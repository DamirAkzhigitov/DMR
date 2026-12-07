from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from accounts.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from market.calendar import SECOND
from market.models import MarketSession, Tick

from .accounting import Balance, can_execute, reserved_cash
from .models import (
    FEE_UNITS,
    MAX_PRICE,
    MAX_QUANTITY,
    STARTING_UNITS,
    DailyAccount,
    DailyResult,
    Fill,
    Order,
    TradingSession,
)

TICK_BATCH = 2048
MAX_OPEN_ORDERS = 100


class TradingError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class OrderRequest:
    request_id: UUID
    side: str
    kind: str
    quantity_millis: int
    limit_price_cents: int | None = None

    def __post_init__(self):
        if (
            not isinstance(self.request_id, UUID)
            or self.side not in Order.Side.values
            or self.kind not in Order.Kind.values
            or type(self.quantity_millis) is not int
            or not 0 < self.quantity_millis <= MAX_QUANTITY
        ):
            raise TradingError("invalid_order")
        if self.kind == Order.Kind.MARKET:
            if self.limit_price_cents is not None:
                raise TradingError("invalid_order")
        elif type(self.limit_price_cents) is not int or not 0 < self.limit_price_cents <= MAX_PRICE:
            raise TradingError("invalid_order")

    def matches(self, order: Order) -> bool:
        return (self.side, self.kind, self.quantity_millis, self.limit_price_cents) == (
            order.side,
            order.kind,
            order.quantity_millis,
            order.limit_price_cents,
        )


def last_sequence(session: MarketSession) -> int:
    return (session.closes_at - session.opens_at) // SECOND - 1


def released_sequence(session: MarketSession, now: datetime) -> int:
    return min(last_sequence(session), (now - session.opens_at) // SECOND)


def open_orders(account: DailyAccount) -> list[Order]:
    return list(account.orders.filter(status=Order.Status.OPEN).order_by("pk"))


def eligible(order: Order, tick: Tick) -> bool:
    if order.kind == Order.Kind.MARKET:
        return True
    if order.side == Order.Side.BUY:
        return tick.price_cents <= order.limit_price_cents
    return tick.price_cents >= order.limit_price_cents


def set_status(order: Order, status: str):
    order.status = status
    order.reserved_units = order.reserved_close_millis = 0
    order.save(update_fields=("status", "reserved_units", "reserved_close_millis"))


def record_fill(account, tick, side, quantity, executed_at, reason, order=None):
    Fill.objects.create(
        account=account,
        order=order,
        tick=tick,
        price_cents=tick.price_cents,
        side=side,
        quantity_millis=quantity,
        executed_at=executed_at,
        reason=reason,
    )


def save_balance(account: DailyAccount, balance: Balance):
    account.cash_units, account.short_proceeds_units = balance.cash, balance.locked
    account.position_millis = balance.position
    account.save(
        update_fields=(
            "cash_units",
            "short_proceeds_units",
            "position_millis",
            "processed_sequence",
        )
    )


def fill_player(account, balance, order, tick, executed_at, pending):
    updated, _, opening = balance.quote(order.side, order.quantity_millis, tick.price_cents)
    if not can_execute(updated, tick.price_cents, opening, pending):
        set_status(order, Order.Status.REJECTED)
        return balance
    record_fill(
        account, tick, order.side, order.quantity_millis, executed_at, Fill.Reason.PLAYER, order
    )
    set_status(order, Order.Status.FILLED)
    return updated


def flatten(account, balance, tick, executed_at, reason):
    side = Order.Side.BUY if balance.position < 0 else Order.Side.SELL
    quantity = abs(balance.position)
    updated, _, _ = balance.quote(side, quantity, tick.price_cents)
    record_fill(account, tick, side, quantity, executed_at, reason)
    return updated


def check_margin(account, balance, tick, at, pending):
    if balance.margin_breached(tick.price_cents):
        balance = flatten(account, balance, tick, at, Fill.Reason.MARGIN)
        for order in pending:
            set_status(order, Order.Status.CANCELED)
        pending.clear()
    return balance


def advance(account: DailyAccount, session: MarketSession, target: int, pending: list[Order]):
    """Called only with the account locked. The checkpoint and fill changes commit together."""
    balance = Balance.from_account(account)
    if target <= account.processed_sequence:
        return balance
    while account.processed_sequence < target and (pending or balance.position < 0):
        previous = account.processed_sequence
        upper = min(target, previous + TICK_BATCH)
        ticks = Tick.objects.filter(session=session, sequence__gt=previous, sequence__lte=upper)
        for tick in ticks.order_by("sequence"):
            if tick.sequence != account.processed_sequence + 1:
                raise TradingError("missing_tick")
            at = session.opens_at + tick.sequence * SECOND
            # Margin has priority; a forced buyback cancels outstanding player orders.
            balance = check_margin(account, balance, tick, at, pending)
            for order in pending[:]:
                if order.accepted_sequence < tick.sequence and eligible(order, tick):
                    pending.remove(order)
                    balance = fill_player(account, balance, order, tick, at, pending)
                    if balance.margin_breached(tick.price_cents):
                        balance = check_margin(account, balance, tick, at, pending)
                        break
            account.processed_sequence = tick.sequence
            if not pending and balance.position >= 0:
                break
        if account.processed_sequence != upper and (pending or balance.position < 0):
            raise TradingError("missing_tick")
    account.processed_sequence = target
    save_balance(account, balance)
    return balance


def verify_player(player_id: int):
    if (
        not User.objects.select_for_update(no_key=True)
        .filter(
            pk=player_id,
            is_verified=True,
            is_active=True,
        )
        .exists()
    ):
        raise TradingError("not_eligible")


def approved_tape(day):
    tape = MarketSession.objects.filter(date=day, approved_at__isnull=False).first()
    if tape is None:
        raise TradingError("market_closed")
    return tape


def live_time(tape: MarketSession):
    now = timezone.now()
    if not tape.opens_at <= now < tape.closes_at:
        raise TradingError("market_closed")
    return now


@transaction.atomic
def submit_order(player_id: int, day, request: OrderRequest):
    verify_player(player_id)
    tape = approved_tape(day)
    session = TradingSession.objects.filter(market_session=tape).first()
    account = (
        DailyAccount.objects.select_for_update()
        .filter(session=session, player_id=player_id)
        .first()
    )
    if account is None:
        live_time(tape)
        session, _ = TradingSession.objects.get_or_create(market_session=tape)
        # Only new accounts take this lock; finalization must not miss a late account.
        session = TradingSession.objects.select_for_update(no_key=True).get(pk=session.pk)
        live_time(tape)
        if session.finalized_at is not None:
            raise TradingError("market_closed")
        account = DailyAccount.objects.create(session=session, player_id=player_id)
    existing = account.orders.filter(request_id=request.request_id).first()
    if existing is not None:
        if not request.matches(existing):
            raise TradingError("request_conflict")
        return existing, False

    now = live_time(tape)
    sequence = released_sequence(tape, now)
    if account.closed_at or sequence < account.processed_sequence:
        raise TradingError("market_closed")
    pending = open_orders(account)
    balance = advance(account, tape, sequence, pending)
    tick = tape.ticks.filter(sequence=sequence).first()
    if tick is None:
        raise TradingError("missing_tick")
    order = Order.objects.create(
        account=account,
        request_id=request.request_id,
        side=request.side,
        kind=request.kind,
        quantity_millis=request.quantity_millis,
        limit_price_cents=request.limit_price_cents,
        accepted_at=now,
        accepted_sequence=sequence,
    )
    if eligible(order, tick):
        updated = fill_player(account, balance, order, tick, now, pending)
        updated = check_margin(account, updated, tick, now, pending)
        if updated != balance:
            save_balance(account, updated)
    else:
        price = order.limit_price_cents
        updated, closing, opening = balance.quote(order.side, order.quantity_millis, price)
        # Sell limits set a floor, not a maximum execution price; recheck collateral on a fill.
        reservation = opening * price + FEE_UNITS if opening else 0
        if (
            len(pending) >= MAX_OPEN_ORDERS
            or not can_execute(updated, price, opening, pending)
            or (
                reservation
                and balance.buying_power(tick.price_cents) < reservation + reserved_cash(pending)
            )
        ):
            set_status(order, Order.Status.REJECTED)
        else:
            order.reserved_close_millis = closing
            order.reserved_units = reservation
            order.save(update_fields=("reserved_close_millis", "reserved_units"))
    return order, True


@transaction.atomic
def cancel_order(player_id: int, day, order_id: int):
    verify_player(player_id)
    tape = approved_tape(day)
    account = (
        DailyAccount.objects.select_for_update(of=("self",))
        .filter(
            session__market_session=tape,
            player_id=player_id,
        )
        .first()
    )
    if account is None:
        raise TradingError("order_not_found")
    order = account.orders.filter(pk=order_id).first()
    if order is None:
        raise TradingError("order_not_found")
    if order.status != Order.Status.OPEN:
        return order
    now = live_time(tape)
    sequence = released_sequence(tape, now)
    if account.closed_at or sequence < account.processed_sequence:
        raise TradingError("market_closed")
    pending = open_orders(account)
    advance(account, tape, sequence, pending)
    order.refresh_from_db()
    if order.status == Order.Status.OPEN:
        set_status(order, Order.Status.CANCELED)
    return order


@transaction.atomic
def process_account(account_id: int, tape: MarketSession, now: datetime):
    account = (
        DailyAccount.objects.select_for_update()
        .filter(pk=account_id, closed_at__isnull=True)
        .first()
    )
    if account is None:
        return
    pending = open_orders(account)
    balance = advance(account, tape, released_sequence(tape, now), pending)
    if now < tape.closes_at:
        return
    for order in pending:
        set_status(order, Order.Status.EXPIRED)
    if balance.position:
        tick = tape.ticks.get(sequence=last_sequence(tape))
        balance = flatten(account, balance, tick, tape.closes_at, Fill.Reason.CLOSE)
        save_balance(account, balance)
    counts = dict(
        account.fills.values("reason").annotate(count=Count("id")).values_list("reason", "count")
    )
    DailyResult.objects.create(
        account=account,
        pnl_units=balance.cash - STARTING_UNITS,
        player_fills=counts.get(Fill.Reason.PLAYER, 0),
        automatic_fills=counts.get(Fill.Reason.MARGIN, 0) + counts.get(Fill.Reason.CLOSE, 0),
    )
    account.closed_at = tape.closes_at
    account.save(update_fields=("closed_at",))


@transaction.atomic
def finalize(session_id: int, now: datetime):
    session = TradingSession.objects.select_for_update(no_key=True).get(pk=session_id)
    if (
        session.finalized_at
        or now < session.market_session.closes_at
        or session.accounts.filter(closed_at__isnull=True).exists()
    ):
        return
    results = list(
        DailyResult.objects.filter(account__session=session, player_fills__gt=0).order_by(
            "-pnl_units", "pk"
        )
    )
    rank, previous = None, None
    for index, result in enumerate(results, start=1):
        if result.pnl_units != previous:
            rank, previous = index, result.pnl_units
        result.rank = rank
    DailyResult.objects.bulk_update(results, ("rank",))
    session.finalized_at = now
    session.save(update_fields=("finalized_at",))


def run_pass(now: datetime):
    tapes = MarketSession.objects.filter(
        approved_at__isnull=False,
        opens_at__lte=now,
        trading__finalized_at__isnull=True,
    ).order_by("opens_at")
    for tape in tapes:
        session, _ = TradingSession.objects.get_or_create(market_session=tape)
        if session.finalized_at:
            continue
        accounts = session.accounts.filter(closed_at__isnull=True)
        if now < tape.closes_at:
            accounts = accounts.filter(
                Q(position_millis__lt=0) | Q(orders__status=Order.Status.OPEN)
            ).distinct()
        for account_id in list(accounts.order_by("pk").values_list("pk", flat=True)):
            process_account(account_id, tape, now)
        if now >= tape.closes_at:
            finalize(session.pk, now)
